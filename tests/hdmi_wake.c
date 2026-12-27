/* SPDX-License-Identifier: GPL-2.0-only */
/* Inserted after the HDMI fixture's type declarations by hdmi_wake.py. */
#include <assert.h>
#define __iomem
#define IS_ERR_OR_NULL(p) (!(p))
#define APPLE_DCP_COPROC_CPU_CONTROL 0
#define dev_info(dev, ...) ((void)(dev))
struct dcp_ext272 { bool running, stopped, dark_held; };
struct apple_dcp {
	struct dcp_ext272 *ext272;
	void *coproc_reg, *rtk, *connector;
	int hdmi_hpd_irq, v27_hpd_low_ms;
	bool external, prefer_typec, typec_work_enabled, s2r_hdmi_irq_disabled;
	bool crashed, hdmi_yielded, hdmi_yield_pending, sleep_v27_torn, ext272_pipe_off;
/* END FIELDS */
enum { PM_SUSPEND_TO_IDLE = 1, PM_SUSPEND_MEM, DEEP, NO_RESTORE };
static int pm_suspend_target_state, masked, disabled, samples, idle, requests, gone;
static bool ext272_stop, borrowed_during_drain;
static struct apple_dcp_typec_route route;
static bool pm_suspend_via_firmware(void) { return pm_suspend_target_state == PM_SUSPEND_MEM; }
static bool pm_dark_wake(void) { return false; }
static void dcp_ext272_dark_finish(struct apple_dcp *d) {}
static void dcp_ext272_gates_log(struct apple_dcp *d, const char *why) {}
static void device_set_wakeup_path(struct device *dev) {}
static void dcp_hdmi_off_hold_end(struct apple_dcp *d) {}
static void dcp_boot_scanout_clear_unplugged(struct apple_dcp *d) {}
static void dcp_boot_scanout_note_unplugged(struct apple_dcp *d) { abort(); }
static void _dcp_poweroff(struct apple_dcp *d, bool unplugged) { abort(); }
static void disconnected_hpd_event(void *con) { gone++; }
static bool dcp_is_typec_output(struct apple_dcp *d) { return !!d->active_typec_route; }
static int dcp_fixed_hdmi_hpd_level(struct apple_dcp *d) { return d->hdmi_hpd->level; }
static void dcp_fabric_hdmi_converter_idle(struct apple_dcp *d) { idle++; }
static void dcp_disable_typec_work(struct apple_dcp *d, bool release)
{
	assert(!release && d->typec_work_enabled && !disabled);
	d->typec_work_enabled = false;
	disabled++;
	if (borrowed_during_drain)
		d->active_typec_route = &route;
}
static void dcp_enable_typec_work(struct apple_dcp *d)
{
	assert(!d->typec_work_enabled && disabled == 1 && masked == 1);
	d->typec_work_enabled = true;
	disabled--;
}
static void disable_irq(int irq)
{
	assert(irq == 42 && !masked && disabled == 1 && !dcp_typec_fabric_lock);
	masked++;
}
static int dcp_resume_ops;
static void dcp_fabric_run_resume(int *ops, struct apple_dcp *d)
{
	assert(d->typec_work_enabled && !d->sleep_v27_hdmi && !d->s2r_hdmi_irq_disabled);
	assert(masked == 1 && !dcp_typec_fabric_lock);
	masked--;
	samples++;
}
static int dcp_dptx_connect(struct apple_dcp *d, int port)
{
	assert(!port && masked && !disabled && !d->crashed && !d->active_typec_route);
	assert(!d->dptxport[0].connected && d->sleep_v27_torn && d->ext272_pipe_off);
	assert(d->hdmi_hpd->level > 0 && !d->hdmi_yielded && reinits == requests + 1);
	reconnect_at = ++order;
	assert(reconnect_at > reinit_at);
	requests++;
	d->dptxport[0].connected = true;
	return 0;
}

/* PRODUCTION */

static void init(struct apple_dcp *d)
{
	static struct dcp_ext272 x;
	static struct device dev;
	static struct gpio_desc hpd;
	static struct phy phy;

	assert(!masked && !disabled && !dcp_typec_fabric_lock);
	the_dcp = d;
	x = (struct dcp_ext272){ .running = true };
	hpd.level = 1;
	*d = (struct apple_dcp){
		.dev = &dev, .ext272 = &x, .coproc_reg = &dev, .rtk = &dev, .connector = &dev,
		.prefer_typec = true, .typec_work_enabled = true, .fixed_phy = &phy,
		.hdmi_hpd = &hpd, .hdmi_hpd_irq = 42, .dptxport[0].connected = true,
	};
	disconnects = disconnect_ret = release_ret = releases = reinits = samples = 0;
	requests = gone = idle = 0;
	borrowed_during_drain = false;
	pm_suspend_target_state = PM_SUSPEND_TO_IDLE;
	ext272_stop = true;
}

static void suspend_link(struct apple_dcp *d)
{
	assert(!dcp_ext272_suspend(d));
	assert(!d->dptxport[0].connected && d->sleep_v27_hdmi && d->sleep_v27_torn);
	assert(d->ext272_pipe_off && !d->v27_hpd_low_ms && locked_at_disconnect);
	assert(masked == 1 && disabled == 1 && !dcp_typec_fabric_lock);
}

static void resume_link(struct apple_dcp *d)
{
	assert(!dcp_ext272_resume(d));
	assert(!d->sleep_v27_hdmi && !masked && !disabled && d->sleep_v27_torn);
	assert(dcp_ext272_resume(d) == NO_RESTORE);
	complete(d);
	assert(!d->sleep_v27_torn);
}

int main(void)
{
	struct apple_dcp d;

	init(&d);
	for (int i = 1; i <= 3; i++) {
		suspend_link(&d);
		resume_link(&d);
		assert(reinits == i && requests == i && samples == i && idle == i);
		assert(d.dptxport[0].connected);
		d.ext272_pipe_off = false;
	}
	puts("PASS repeated s2idle with HPD continuously high, one request per wake");
	for (int level = 0; level >= -1; level--) {
		init(&d);
		suspend_link(&d);
		d.hdmi_hpd->level = level;
		resume_link(&d);
		assert(!requests && !d.dptxport[0].connected && gone == (level == 0));
	}
	puts("PASS cable removal and GPIO read error during sleep");
#define SKIP(change, result) do { \
	init(&d); change; assert(dcp_ext272_suspend(&d) == (result)); \
	assert(!masked && !disabled && !disconnects && !samples && !d.sleep_v27_hdmi); \
} while (0)
	SKIP(d.prefer_typec = false, 0);
	SKIP(d.hdmi_hpd = NULL, 0);
	SKIP(d.hdmi_hpd_irq = 0, 0);
	SKIP(d.fixed_phy = NULL, 0);
	SKIP(d.active_typec_route = &route, 0);
	SKIP(d.hdmi_yield_pending = true, 0);
	SKIP(d.hdmi_yielded = true, 0);
	SKIP(d.s2r_hdmi_irq_disabled = true, 0);
	SKIP(d.typec_work_enabled = false, 0);
	SKIP(d.dptxport[0].connected = false, 0);
	SKIP(d.crashed = true, 0);
	SKIP(d.external = true, 0);
	SKIP(d.ext272->stopped = true, 0);
	SKIP(d.ext272->running = false, 0);
	SKIP(pm_suspend_target_state = PM_SUSPEND_MEM, DEEP);
	SKIP(pm_suspend_target_state = PM_SUSPEND_MEM; ext272_stop = false, 0);
	puts("PASS unrelated outputs, USB-C ownership, work/IRQ guards and deep sleep");
	init(&d);
	borrowed_during_drain = true;
	assert(!dcp_ext272_suspend(&d));
	assert(!disconnects && !requests && samples == 1 && d.dptxport[0].connected);
	for (int fault = 0; fault < 3; fault++) {
		init(&d);
		suspend_link(&d);
		if (!fault)
			d.active_typec_route = &route;
		else if (fault == 1)
			d.crashed = true;
		else
			d.hdmi_yielded = true;
		resume_link(&d);
		assert(!reinits && !requests && !idle && samples == 1);
	}
	puts("PASS concurrent handover and firmware loss, no HDMI reinit on a busy pipeline");
	for (int stuck = 0; stuck <= 1; stuck++) {
		init(&d);
		disconnect_ret = -16;
		release_ret = stuck ? -110 : 0;
		assert(dcp_ext272_suspend(&d) == -16);
		assert(releases == 1 && locked_at_release && !d.sleep_v27_hdmi);
		assert(!masked && !disabled && samples == 1 && !d.v27_hpd_low_ms);
		assert(reinits == !stuck && requests == !stuck && d.dptxport[0].connected);
		assert(dcp_ext272_resume(&d) == NO_RESTORE);
		complete(&d);
		assert(!d.sleep_v27_torn);
	}
	puts("PASS failed suspend unwinds once, no live PHY reset when release times out");
	return 0;
}
