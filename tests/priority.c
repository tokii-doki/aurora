// SPDX-License-Identifier: GPL-2.0-only
/* Hardware, workqueue and KMS stand-ins. The allocator and worker come from Linux. */
#define WRITE_ONCE(x, v) ((x) = (v))
#define lockdep_assert_held(x) ((void)0)
#define dev_info(...) ((void)0)
#define msecs_to_jiffies(ms) (ms)
#define DRM_MODE_CONNECTOR_USB 1
#define DCP_FIRMWARE_V_14_7 14
#define list_for_each_entry(p, head, member) for (p = *(head); p; p = p->next)

struct connector { bool connected; };
struct crtc { struct { bool enabled; } base; };
struct apple_dcp {
	bool prefer_typec, hdmi_yield_pending, hdmi_yielded, tunnel_waiting;
	bool active, typec_work_enabled, clamshell, clamshell_free, external, held;
	int fixed_connector_type, fw_compat;
	struct crtc *crtc;
	struct connector *fixed_connector, *connector, dptxport[1];
	struct apple_dcp_typec_route *active_typec_route;
	int *hdmi_hpd;
};
struct apple_dcp_typec_route {
	struct dcp_fabric_route core;
	struct apple_dcp *dcp;
	struct apple_dcp_typec_route *next;
	bool dpin[DCP_FABRIC_DPIN_MAX];
};
struct apple_dcp_typec_port {
	struct dcp_fabric_port core;
	struct apple_dcp_typec_route *owner, *routes;
	struct apple_dcp_typec_port *next;
	bool dp_wanted, dp_hpd;
};
static struct apple_dcp_typec_port port, *dcp_typec_ports = &port;
static struct apple_dcp hybrid, dedicated;
static struct dcp_fabric_pipeline h, u;
static struct apple_dcp_typec_route hr, ur;
static struct connector hdmi;
static struct crtc crtc;
static bool dcp_fabric_sleeping, j516c_typec_first, claim;
static int hpd, releases, restores, delay;

#define dcp_typec_safe_held(d) ((d)->held)
#define dcp_route_tunnel_clock_blocked(r) ((r)->core.tunnel_clock_blocked)
#define dcp_typec_ordered_dual_stream() dcp_fabric_ordered_dual_stream(true, true)
#define dcp_typec_port_follows(p) false
#define dcp_typec_hybrid_first() false
#define dcp_typec_port_handback(p) false
#define gpiod_get_value_cansleep(p) (*(p))
#define mod_delayed_work(q, w, ms) ((void)(delay = (ms)))

static bool dcp_typec_route_fixed_output_busy(struct apple_dcp_typec_route *r);
static void dcp_fabric_snapshot_port(struct apple_dcp_typec_port *p, bool tunnel)
{
	h.fixed_busy = dcp_typec_route_fixed_output_busy(&hr);
	h.owned = !!hybrid.active_typec_route || hybrid.held;
}
static struct apple_dcp_typec_route *dcp_fabric_real_route(struct dcp_fabric_route *r)
{
	return r ? container_of(r, struct apple_dcp_typec_route, core) : NULL;
}
static void dcp_hdmi_yield_link(struct apple_dcp *d)
{
	assert(d == &hybrid && !d->active_typec_route);
	releases++;
	hdmi.connected = false;
	d->dptxport[0].connected = false;
}
static void dcp_hdmi_update_locked(struct apple_dcp *d, bool irq)
{
	assert(!d->hdmi_yielded && !d->hdmi_yield_pending);
	restores++;
}
static void dcp_typec_route_waiting(void)
{
	assert(!crtc.base.enabled && !hybrid.dptxport[0].connected);
	assert(!dcp_typec_route_fixed_output_busy(&hr));
	if (claim && port.dp_hpd) {
		hybrid.active_typec_route = port.owner = &hr;
		hybrid.hdmi_yielded = false;
	}
}

/* PRODUCTION */

static void reset(void)
{
	crtc.base.enabled = hdmi.connected = true;
	claim = j516c_typec_first = true;
	hpd = 1;
	delay = -1;
	releases = restores = 0;
	dcp_fabric_sleeping = false;
	hybrid = (struct apple_dcp) {
		.prefer_typec = true, .hdmi_hpd = &hpd, .fixed_connector = &hdmi,
		.connector = &hdmi, .active = true, .typec_work_enabled = true,
		.crtc = &crtc, .fw_compat = 27,
	};
	h = (struct dcp_fabric_pipeline) {
		.has_fixed = true, .bound = true, .services_ready = true, .crtc_index = 1,
	};
	u = (struct dcp_fabric_pipeline) {
		.bound = true, .services_ready = true, .crtc_index = 2,
	};
	ur = (struct apple_dcp_typec_route) { .core.pipeline = &u, .dcp = &dedicated };
	hr = (struct apple_dcp_typec_route) {
		.core = { .pipeline = &h, .next = &ur.core }, .dcp = &hybrid,
		.next = &ur, .dpin = { true, true },
	};
	port = (struct apple_dcp_typec_port) {
		.routes = &hr, .dp_wanted = true, .dp_hpd = true,
		.core = { .routes = &hr.core, .preferred = &hr.core },
	};
}

static void drain(void)
{
	u.services_ready = false;
	assert(!dcp_typec_free_route(&port) && delay == 0);
	dcp_j516c_yield_work(&hybrid);
	assert(releases == 1 && delay == DCP_HYBRID_SETTLE_MS);
	assert(dcp_typec_route_fixed_output_busy(&hr));
}

int main(void)
{
	struct dcp_fabric_policy policy = {0};
	int error;

	reset();
	assert(dcp_typec_free_route(&port) == &ur && delay == -1);
	hpd = hdmi.connected = false;
	assert(dcp_typec_free_route(&port) == &ur && delay == -1);
	for (int pin = 0; pin < 2; pin++)
		assert(dcp_fabric_tunnel_candidate(&port.core, &policy, NULL, false,
						  pin, true, &error) == &ur.core);

	reset(); drain(); crtc.base.enabled = false;
	dcp_j516c_yield_work(&hybrid);
	assert(port.owner == &hr && !restores && !hybrid.hdmi_yielded);
	reset(); drain(); dcp_j516c_yield_work(&hybrid);
	assert(restores == 1 && !port.owner);
	reset(); drain(); crtc.base.enabled = false; hybrid.dptxport[0].connected = true;
	dcp_j516c_yield_work(&hybrid);
	assert(restores == 1 && !port.owner);
	reset(); drain(); crtc.base.enabled = false; claim = false;
	dcp_j516c_yield_work(&hybrid);
	assert(delay == DCP_HYBRID_COOLDOWN_MS && !restores);
	dcp_j516c_yield_work(&hybrid);
	assert(restores == 1 && !hybrid.hdmi_yielded);

	reset(); port.dp_hpd = false; u.owned = true;
	assert(!dcp_typec_free_route(&port) && delay == -1);
	dcp_j516c_request_typec(&port, 1);
	assert(delay == 0);
	dcp_j516c_yield_work(&hybrid);
	crtc.base.enabled = false;
	dcp_j516c_yield_work(&hybrid);
	dcp_fabric_snapshot_port(&port, true);
	assert(dcp_fabric_tunnel_candidate(&port.core, &policy, NULL, false, 1,
					  true, &error) == &hr.core);

	reset(); hr.core.tunnel_clock_blocked = BIT(0); dcp_j516c_request_typec(&port, 0);
	assert(delay == -1);
	reset(); j516c_typec_first = false; dcp_j516c_request_typec(&port, -1);
	assert(delay == -1);
	reset(); hybrid.held = true; dcp_j516c_request_typec(&port, -1);
	assert(delay == -1);
	reset(); dcp_fabric_sleeping = true; dcp_j516c_request_typec(&port, -1);
	assert(delay == -1);
	reset(); hybrid.prefer_typec = false; dcp_j516c_request_typec(&port, -1);
	assert(delay == -1);
	reset(); dcp_j516c_request_typec(&port, -1); port.dp_hpd = false;
	dcp_j516c_yield_work(&hybrid);
	assert(!releases && !hybrid.hdmi_yield_pending);
	puts("PASS J516c direct DP, DP tunnels, HDMI handover, timeout, empty dock and guards");
}
