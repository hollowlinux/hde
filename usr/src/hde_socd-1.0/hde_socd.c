// SPDX-License-Identifier: GPL-2.0
/*
 * hde_socd: SOCD cleaner + "w-release" for keyboards, in-kernel (port of nulls.c).
 *
 * An input *filter* handler sees every key event before evdev/kbd. Events for keys that
 * our virtual keyboard can emit are swallowed and re-emitted on "hde-socd" after the
 * rules are applied, so the compositor/game only ever sees the cleaned stream.
 * Everything is a module parameter, changeable live via /sys/module/hde_socd/parameters/
 * (use the hde-socd script).
 *
 *   enabled    1/0   master switch (0 = pure pass-through, safe fallback)
 *   pairs      "30:32,17:31"  opposing key pairs by keycode (default A:D)
 *   mode       0 = last input wins, 1 = neutral (both released)
 *   wrelease   1/0   release wr_key while wr_mod is held (default W released while SPACE held)
 *   wr_key / wr_mod  keycodes (default 17 / 57)
 *   toggle_key keycode that flips wrelease on press (default 67 = F9, 0 = off)
 *
 * A release of a key we never saw pressed (held before we attached) is passed through,
 * so nothing gets stuck when enabling or loading with keys down.
 */
#include <linux/module.h>
#include <linux/input.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/string.h>
#include <linux/moduleparam.h>
#include <linux/bitops.h>

MODULE_AUTHOR("hde");
MODULE_DESCRIPTION("SOCD cleaning and w-release for keyboards");
MODULE_LICENSE("GPL");

#define MAX_PAIRS 8

static int p_enabled  = 1;
static int p_mode     = 0;
static int p_wrelease = 1;
static int p_wr_key   = KEY_W;
static int p_wr_mod   = KEY_SPACE;
static int p_toggle   = KEY_F9;

static DEFINE_SPINLOCK(socd_lock);
static struct input_dev *vdev;
static bool phys[KEY_CNT], virt[KEY_CNT], prev[KEY_CNT];
static u16 pa[MAX_PAIRS] = { KEY_A }, pb[MAX_PAIRS] = { KEY_D }, plast[MAX_PAIRS];
static int npairs = 1;

/* ---- rules (caller holds socd_lock) ------------------------------------ */
static bool eff(unsigned int c)
{
	int i;

	if (!phys[c])
		return false;
	for (i = 0; i < npairs; i++) {
		unsigned int o;

		if (c != pa[i] && c != pb[i])
			continue;
		o = (c == pa[i]) ? pb[i] : pa[i];
		if (o < KEY_CNT && phys[o])
			return p_mode ? false : (plast[i] == c);
	}
	if (p_wrelease && c == (unsigned int)p_wr_key &&
	    p_wr_mod >= 0 && p_wr_mod < KEY_CNT && phys[p_wr_mod])
		return false;
	return true;
}

static void recalc_locked(void)
{
	unsigned int c;

	for (c = 0; c < KEY_CNT; c++)
		virt[c] = eff(c);
}

static void flush_locked(void)
{
	unsigned int c;
	bool changed = false;

	if (!vdev)
		return;
	for (c = 0; c < KEY_CNT; c++) {
		if (virt[c] != prev[c]) {
			input_event(vdev, EV_KEY, c, virt[c]);
			prev[c] = virt[c];
			changed = true;
		}
	}
	if (changed)
		input_sync(vdev);
}

static void socd_resync(void)
{
	unsigned long flags;

	spin_lock_irqsave(&socd_lock, flags);
	if (!p_enabled)
		memset(phys, 0, sizeof(phys));
	recalc_locked();
	flush_locked();
	spin_unlock_irqrestore(&socd_lock, flags);
}

/* ---- the filter -------------------------------------------------------- */
static bool socd_filter(struct input_handle *handle, unsigned int type,
			unsigned int code, int value)
{
	unsigned long flags;
	bool drop = false;
	int i;

	if (!READ_ONCE(p_enabled) || !vdev)
		return false;

	if (type == EV_KEY) {
		if (code >= KEY_CNT || !test_bit(code, vdev->keybit))
			return false;

		spin_lock_irqsave(&socd_lock, flags);
		if (value == 2) {
			drop = phys[code];		/* vdev does its own repeat */
		} else if (value == 1) {
			phys[code] = true;
			for (i = 0; i < npairs; i++)
				if (code == pa[i] || code == pb[i])
					plast[i] = code;
			if (p_toggle && code == (unsigned int)p_toggle) {
				p_wrelease = !p_wrelease;
				pr_info("hde_socd: w-release %s\n", p_wrelease ? "on" : "off");
			}
			recalc_locked();
			drop = true;
		} else if (phys[code]) {
			phys[code] = false;
			recalc_locked();
			drop = true;
		}					/* else: release of a key pressed before we attached, pass */
		spin_unlock_irqrestore(&socd_lock, flags);
		return drop;
	}

	if (type == EV_SYN && code == SYN_REPORT) {
		spin_lock_irqsave(&socd_lock, flags);
		flush_locked();
		spin_unlock_irqrestore(&socd_lock, flags);
	}
	return false;
}

/* ---- handler plumbing -------------------------------------------------- */
static int socd_connect(struct input_handler *handler, struct input_dev *dev,
			const struct input_device_id *id)
{
	struct input_handle *handle;
	int err;

	if (dev == vdev)
		return -ENODEV;

	handle = kzalloc(sizeof(*handle), GFP_KERNEL);
	if (!handle)
		return -ENOMEM;
	handle->dev = input_get_device(dev);
	handle->handler = handler;
	handle->name = "hde_socd";

	err = input_register_handle(handle);
	if (err)
		goto err_put;
	err = input_open_device(handle);
	if (err)
		goto err_unreg;
	pr_info("hde_socd: attached to %s\n", dev->name ? dev->name : "?");
	return 0;

err_unreg:
	input_unregister_handle(handle);
err_put:
	input_put_device(handle->dev);
	kfree(handle);
	return err;
}

static void socd_disconnect(struct input_handle *handle)
{
	unsigned long flags;
	unsigned int c;

	/* device went away: its held keys will never be released by it */
	spin_lock_irqsave(&socd_lock, flags);
	for_each_set_bit(c, handle->dev->key, KEY_CNT)
		phys[c] = false;
	recalc_locked();
	flush_locked();
	spin_unlock_irqrestore(&socd_lock, flags);

	input_close_device(handle);
	input_unregister_handle(handle);
	input_put_device(handle->dev);
	kfree(handle);
}

static const struct input_device_id socd_ids[] = {
	{
		.flags = INPUT_DEVICE_ID_MATCH_EVBIT | INPUT_DEVICE_ID_MATCH_KEYBIT,
		.evbit = { BIT_MASK(EV_KEY) },
		.keybit = { [BIT_WORD(KEY_A)] = BIT_MASK(KEY_A) },
	},
	{ }
};
MODULE_DEVICE_TABLE(input, socd_ids);

static struct input_handler socd_handler = {
	.filter		= socd_filter,
	.connect	= socd_connect,
	.disconnect	= socd_disconnect,
	.name		= "hde_socd",
	.id_table	= socd_ids,
};

/* ---- parameters -------------------------------------------------------- */
static int resync_set(const char *val, const struct kernel_param *kp)
{
	int ret = param_set_int(val, kp);

	if (!ret)
		socd_resync();
	return ret;
}
static const struct kernel_param_ops resync_ops = { .set = resync_set, .get = param_get_int };

module_param_cb(enabled,    &resync_ops, &p_enabled,  0644);
module_param_cb(mode,       &resync_ops, &p_mode,     0644);
module_param_cb(wrelease,   &resync_ops, &p_wrelease, 0644);
module_param_cb(wr_key,     &resync_ops, &p_wr_key,   0644);
module_param_cb(wr_mod,     &resync_ops, &p_wr_mod,   0644);
module_param_cb(toggle_key, &resync_ops, &p_toggle,   0644);
MODULE_PARM_DESC(enabled, "master switch, 0 = pass-through");
MODULE_PARM_DESC(mode, "0 = last input wins, 1 = neutral");
MODULE_PARM_DESC(wrelease, "release wr_key while wr_mod is held");
MODULE_PARM_DESC(wr_key, "keycode released by w-release (default 17 = W)");
MODULE_PARM_DESC(wr_mod, "keycode that triggers w-release (default 57 = SPACE)");
MODULE_PARM_DESC(toggle_key, "keycode that toggles wrelease (default 67 = F9, 0 = none)");

static int pairs_set(const char *val, const struct kernel_param *kp)
{
	char buf[96], *p, *tok;
	u16 a[MAX_PAIRS], b[MAX_PAIRS];
	unsigned long flags;
	int n = 0, i;

	if (strscpy(buf, val, sizeof(buf)) < 0)
		return -E2BIG;
	p = strim(buf);
	while ((tok = strsep(&p, ",")) != NULL && *tok) {
		unsigned int x, y;

		if (n >= MAX_PAIRS || sscanf(tok, "%u:%u", &x, &y) != 2 ||
		    x == 0 || y == 0 || x >= KEY_CNT || y >= KEY_CNT)
			return -EINVAL;
		a[n] = x;
		b[n] = y;
		n++;
	}
	spin_lock_irqsave(&socd_lock, flags);
	for (i = 0; i < n; i++) {
		pa[i] = a[i];
		pb[i] = b[i];
		plast[i] = 0;
	}
	npairs = n;
	spin_unlock_irqrestore(&socd_lock, flags);
	socd_resync();
	return 0;
}

static int pairs_get(char *buffer, const struct kernel_param *kp)
{
	unsigned long flags;
	int i, len = 0;

	spin_lock_irqsave(&socd_lock, flags);
	for (i = 0; i < npairs; i++)
		len += scnprintf(buffer + len, PAGE_SIZE - len, "%s%u:%u", i ? "," : "", pa[i], pb[i]);
	spin_unlock_irqrestore(&socd_lock, flags);
	return len;
}
static const struct kernel_param_ops pairs_ops = { .set = pairs_set, .get = pairs_get };
module_param_cb(pairs, &pairs_ops, NULL, 0644);
MODULE_PARM_DESC(pairs, "opposing keycode pairs, e.g. 30:32,17:31 (default A:D)");

/* ---- init/exit ---------------------------------------------------------- */
static int __init socd_init(void)
{
	int err;
	unsigned int c;

	vdev = input_allocate_device();
	if (!vdev)
		return -ENOMEM;
	vdev->name = "hde-socd";
	vdev->phys = "hde-socd/input0";
	vdev->id.bustype = BUS_VIRTUAL;
	vdev->id.vendor  = 0x1234;
	vdev->id.product = 0x5679;
	__set_bit(EV_KEY, vdev->evbit);
	__set_bit(EV_REP, vdev->evbit);
	for (c = KEY_ESC; c < BTN_TRIGGER_HAPPY; c++) {
		if (c >= BTN_MISC && c < KEY_OK)	/* mouse/gamepad buttons: not ours */
			continue;
		__set_bit(c, vdev->keybit);
	}
	err = input_register_device(vdev);
	if (err) {
		input_free_device(vdev);
		vdev = NULL;
		return err;
	}
	err = input_register_handler(&socd_handler);
	if (err) {
		input_unregister_device(vdev);
		vdev = NULL;
		return err;
	}
	pr_info("hde_socd: loaded (enabled=%d)\n", p_enabled);
	return 0;
}

static void __exit socd_exit(void)
{
	struct input_dev *d;
	unsigned long flags;

	input_unregister_handler(&socd_handler);	/* disconnects every keyboard */

	spin_lock_irqsave(&socd_lock, flags);
	memset(phys, 0, sizeof(phys));
	recalc_locked();
	flush_locked();
	d = vdev;
	vdev = NULL;
	spin_unlock_irqrestore(&socd_lock, flags);

	input_unregister_device(d);
	pr_info("hde_socd: unloaded\n");
}

module_init(socd_init);
module_exit(socd_exit);
