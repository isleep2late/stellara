// Stellara Live Wallpaper – Cinnamon extension.
// Draws the animated sky inside Cinnamon's own background layer (just above the normal wallpaper),
// so desktop icons and windows always stay on top. Everything runs on the GPU:
//   * one GLSL shader paints the sky, nebulae, three parallax star layers and meteors;
//   * each real galaxy photo is a GPU texture that Clutter moves, scales and spins.
// Same schedule as desktop/live.py and stellara.py, so it never loops.
// Energy: 30 fps on AC, 10 fps on battery, 1 fps when a maximized/fullscreen window covers the desktop,
// 0 fps while the screen is locked.

const { Clutter, GLib, Gio, GObject, Cinnamon, Cogl, GdkPixbuf, Meta } = imports.gi;

const HOME = GLib.get_home_dir();
const CONF = HOME + '/.stellara/config.json';
const LIVE_DIR = HOME + '/.stellara/live';
const REPO = HOME + '/stellara';
const GAL_SLOT = 90 * 60, GAL_LIFE = 3, SPIN = 40 * 60;
const LAYER_SPEED = [2.0, 4.5, 9.0], LAYER_CELL = [9.0, 22.0, 55.0];

let PALETTES = { natural: ['#ffffff', '#ffd2a1', '#a8c8ff'] };

// ---------------------------------------------------------------- helpers
function hash01(...xs) { // FNV-1a over little-endian 32-bit ints, identical to stellara.py
    let h = 2166136261;
    for (let x of xs) {
        x = ((Math.floor(x) % 4294967296) + 4294967296) % 4294967296;
        for (let k = 0; k < 4; k++) { h = Math.imul(h ^ (Math.floor(x / 2 ** (8 * k)) & 255), 16777619) >>> 0; }
    }
    return h / 4294967296;
}
function hexf(h) { h = h.replace('#', ''); return [0, 2, 4].map(i => parseInt(h.substr(i, 2), 16) / 255); }
function readJSON(path, fallback) {
    try { let [ok, data] = GLib.file_get_contents(path); return ok ? JSON.parse(new TextDecoder().decode(data)) : fallback; }
    catch (e) { return fallback; }
}

// ---------------------------------------------------------------- shaders
const SKY_DECL = `
uniform vec2 uRes; uniform float uTwk, uRot, uLight;
uniform vec2 uCam0, uCam1, uCam2, uNeb;
uniform vec3 uP0, uP1, uP2;
uniform vec4 uMet; uniform float uMetT;
const float TAU = 6.2831853;
float h12(vec2 p){ p = mod(p, 4096.); vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
vec2  h22(vec2 p){ p = mod(p, 4096.); vec3 q = fract(vec3(p.xyx) * vec3(.1031,.1030,.0973)); q += dot(q, q.yzx + 33.33); return fract((q.xx + q.yz) * q.zy); }
float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
  return mix(mix(h12(mod(i,256.)), h12(mod(i+vec2(1.,0.),256.)), f.x), mix(h12(mod(i+vec2(0.,1.),256.)), h12(mod(i+vec2(1.,1.),256.)), f.x), f.y); }
float fbm(vec2 p){ float a = .5, s = 0.; for (int i = 0; i < 5; i++){ s += a * vnoise(p); p = p * 2.03 + 17.; a *= .5; } return s; }
mat2 rot(float a){ float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
vec3 pal(float k){ return k < .33 ? uP0 : (k < .66 ? uP1 : uP2); }
vec3 stars(vec2 px, float cs, float dens, float big){
  vec2 p = px / cs, c = floor(p); vec3 acc = vec3(0.);
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++){
    vec2 id = c + vec2(float(x), float(y));
    if (h12(id + 3.1) > dens) continue;
    vec2 sp = id + .15 + .7 * h22(id);
    vec2 d = (p - sp) * cs;
    float mag = pow(h12(id + 7.7), 7.) * big;
    float k = floor(10. + 30. * h12(id + 1.9));
    float tw = .72 + .28 * sin(uTwk * k * TAU / 3600. + TAU * h12(id + 5.3));
    float r = .55 + 1.6 * mag;
    float core = exp(-dot(d, d) / (r * r));
    float spike = mag > .45 ? (exp(-abs(d.x) * 1.4) * exp(-abs(d.y) * .09) + exp(-abs(d.y) * 1.4) * exp(-abs(d.x) * .09)) * .35 * mag : 0.;
    float halo = exp(-length(d) / (2.5 + 5. * mag)) * .25 * mag;
    vec3 col = mix(vec3(1.), h12(id + 9.1) < .6 ? pal(h12(id + 4.4)) : vec3(1.), .5);
    acc += col * (core + spike + halo) * (.3 + .9 * mag) * tw;
  }
  return acc;
}
`;
const SKY_CODE = `
vec2 frag = cogl_tex_coord_in[0].xy * uRes, ctr = uRes * .5;
float diag = length(uRes);
vec2 uv = rot(uRot) * (frag - ctr);
vec3 sky = mix(vec3(3., 4., 12.) / 255., mix(vec3(10., 8., 28.) / 255., uP2, .25), frag.y / uRes.y);
vec2 np = (uv + uNeb) / (diag * .35);
sky += uP0 * smoothstep(.45, .85, fbm(np)) * .22 + uP1 * smoothstep(.5, .9, fbm(np * 1.7 + 5.)) * .16;
vec3 col = sky + stars(uv + uCam0, 9., .30, .5) * .55 + stars(uv + uCam1, 22., .40, .8) + stars(uv + uCam2, 55., .55, 1.);
if (uMetT >= 0.){
  vec2 a = uMet.xy + uMet.zw * diag * .25 * uMetT, b = a - uMet.zw * diag * .12;
  vec2 pa = frag - b, ba = a - b; float hh = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.);
  float d = length(pa - ba * hh);
  col += mix(uP1, vec3(1.), hh) * exp(-d * d / 2.5) * hh * sin(3.14159 * uMetT) * 1.6;
}
vec3 veil = mix(mix(vec3(.69, .69, .75), uP1, .45), mix(vec3(.75, .75, .82), uP0, .35), frag.y / uRes.y) * .78;
col = mix(col, 1. - (1. - col) * (1. - veil), uLight);
cogl_color_out = vec4(col, 1.);
`;
const GAL_DECL = `
uniform float uA, uSwirl, uTintAmt, uLight; uniform vec3 uP0;
mat2 rot(float a){ float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
`;
const GAL_CODE = `
vec2 q = cogl_tex_coord_in[0].xy - .5;
float r = length(q);
q = rot(uSwirl * (.5 - r)) * q;                       // gentle differential "breathing" of the arms
vec3 c = texture2D(cogl_sampler, q + .5).rgb;
c = max(c - .05, 0.) * 1.06;
float l = dot(c, vec3(.3, .59, .11));
c = mix(c, l * mix(uP0, vec3(1.), .3) * 1.25, uTintAmt);
float m = smoothstep(.5, .32, r) * uA;
float al = clamp(.7 + l * 3., 0., 1.) * m * (1. - .6 * uLight);   // darkens the sky behind the galaxy
cogl_color_out = vec4(c * m, al);
`;

// Cinnamon.GLSLEffect builds its pipeline once per *class*, so the sky and the galaxy effects
// need separate classes. Type names are made unique so an extension reload can re-register them.
function makeEffect(decl, code) {
    return GObject.registerClass({ GTypeName: 'StellaraEffect' + Math.floor(Math.random() * 1e9) },
        class extends Cinnamon.GLSLEffect {
            _init() { this._locs = {}; super._init(); }
            vfunc_build_pipeline() { this.add_glsl_snippet(Cinnamon.SnippetHook.FRAGMENT, decl, code, true); }
            set(name, ...v) {
                if (!(name in this._locs)) this._locs[name] = this.get_uniform_location(name);
                this.set_uniform_float(this._locs[name], v.length, v);
            }
        });
}
const SkyEffect = makeEffect(SKY_DECL, SKY_CODE);
const GalEffect = makeEffect(GAL_DECL, GAL_CODE);

// ---------------------------------------------------------------- wallpaper
class Stellara {
    constructor() {
        PALETTES = readJSON(REPO + '/palettes.json', PALETTES);
        this.cfg = {}; this.images = {}; this.timer = 0; this.poll = 0; this.fps = 30;
        this.onBattery = false; this.locked = false; this.covered = false;
        this.group = new Clutter.Actor({ reactive: false });
        this.sky = new Clutter.Actor({ background_color: new Clutter.Color({ red: 0, green: 0, blue: 0, alpha: 255 }) });
        this.skyFx = new SkyEffect(); this.sky.add_effect(this.skyFx);
        this.group.add_child(this.sky);
        this.gals = [0, 1, 2].map(() => {
            let a = new Clutter.Actor({ visible: false }); a.set_pivot_point(.5, .5);
            let fx = new GalEffect(); a.add_effect(fx); a._fx = fx; a._path = null;
            this.group.add_child(a); return a;
        });
        // insert right above Cinnamon's normal wallpaper, below every window (incl. desktop icons)
        // Attach as a child of Cinnamon's own wallpaper actor: it is always painted beneath every window,
        // including the desktop-icons window. (window_group itself is re-sorted by the window manager,
        // so custom actors placed there can end up above apps.)
        global.background_actor.add_child(this.group);
        this.resize(); this._sizeId = global.display.connect('workareas-changed', () => this.resize());
        this.upower = null;
        try {
            this.upower = Gio.DBusProxy.new_for_bus_sync(Gio.BusType.SYSTEM, Gio.DBusProxyFlags.NONE, null,
                'org.freedesktop.UPower', '/org/freedesktop/UPower', 'org.freedesktop.UPower', null);
        } catch (e) { }
        this.prepare();
        this.refreshState();
        this.poll = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, 15, () => { this.refreshState(); return GLib.SOURCE_CONTINUE; });
        this.fetch = GLib.timeout_add_seconds(GLib.PRIORITY_LOW, 6 * 3600, () => { this.prepare(); return GLib.SOURCE_CONTINUE; });
    }

    resize() {
        let [w, h] = global.display.get_size();
        this.W = w; this.H = h; this.group.set_size(w, h); this.sky.set_size(w, h);
    }

    prepare() {  // let the Python side fetch new NASA photos (if online) and pre-crop them for the GPU
        try { GLib.spawn_command_line_async(`nice -n 19 python3 ${REPO}/desktop/stellara.py --prepare-live`); } catch (e) { global.logError('Stellara: ' + e); }
    }

    pool() {
        let out = [];
        try {
            let en = Gio.File.new_for_path(LIVE_DIR).enumerate_children('standard::name', 0, null), fi;
            while ((fi = en.next_file(null))) if (fi.get_name().endsWith('.jpg')) out.push(LIVE_DIR + '/' + fi.get_name());
        } catch (e) { }
        return out.sort();
    }

    image(path) {
        if (this.images[path]) return this.images[path];
        let pb = GdkPixbuf.Pixbuf.new_from_file(path), img = new Clutter.Image();
        img.set_data(pb.get_pixels(), pb.get_has_alpha() ? Cogl.PixelFormat.RGBA_8888 : Cogl.PixelFormat.RGB_888,
                     pb.get_width(), pb.get_height(), pb.get_rowstride());
        let keys = Object.keys(this.images); if (keys.length > 4) delete this.images[keys[0]];
        return (this.images[path] = img);
    }

    refreshState() {
        this.cfg = Object.assign({ palette: 'natural', mode: 'dark', fps_ac: 30, fps_battery: 10, seed: 7 }, readJSON(CONF, {}));
        try { this.onBattery = !!this.upower.get_cached_property('OnBattery').unpack(); } catch (e) { this.onBattery = false; }
        try {
            let r = Gio.DBus.session.call_sync('org.cinnamon.ScreenSaver', '/org/cinnamon/ScreenSaver', 'org.cinnamon.ScreenSaver',
                'GetActive', null, null, Gio.DBusCallFlags.NONE, 500, null);
            this.locked = r.deep_unpack()[0];
        } catch (e) { this.locked = false; }
        let fw = global.display.focus_window;
        this.covered = !!fw && (fw.is_fullscreen() || fw.get_maximized() === Meta.MaximizeFlags.BOTH);
        this._pool = this.pool();
        let fps = this.locked ? 0 : this.covered ? 1 : (this.onBattery ? this.cfg.fps_battery : this.cfg.fps_ac);
        if (fps !== this.fps || !this.timer) {
            if (this.timer) GLib.source_remove(this.timer); this.timer = 0; this.fps = fps;
            if (fps > 0) this.timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, Math.round(1000 / fps), () => { this.frame(); return GLib.SOURCE_CONTINUE; });
        }
        this.frame();
    }

    galaxies(t, pool, seed) {
        let out = [], k0 = Math.floor(t / GAL_SLOT), W = this.W, H = this.H, diag = Math.hypot(W, H), n = pool.length;
        for (let k = k0 - GAL_LIFE + 1; k <= k0; k++) {
            let h = i => hash01(k, seed, 700 + i);
            let age = (t - k * GAL_SLOT) / (GAL_SLOT * GAL_LIFE);
            let cyc = Math.floor(k / n), order = [...Array(n).keys()].sort((a, b) => hash01(cyc, seed, a) - hash01(cyc, seed, b));
            let ang = h(0) * 2 * Math.PI, off = (h(1) - .5) * .5 * Math.min(W, H), dx = Math.cos(ang), dy = Math.sin(ang), R = diag * .62;
            out.push({ path: pool[order[((k % n) + n) % n]], cx: W / 2 + dx * R * (2 * age - 1) - dy * off, cy: H / 2 + dy * R * (2 * age - 1) + dx * off,
                       size: Math.min(W, H) * (.55 + .4 * h(2)),
                       spin: (h(3) < .5 ? 1 : -1) * 360 * (t % SPIN) / SPIN + h(4) * 360,
                       alpha: Math.max(0, Math.min(1, age * 8, (1 - age) * 8)) });
        }
        return out;
    }

    frame() {
        let t = Date.now() / 1000, W = this.W, H = this.H, cfg = this.cfg, seed = cfg.seed;
        let cols = (PALETTES[cfg.palette] || PALETTES.natural).map(hexf);
        let hr = new Date().getHours(), light = cfg.mode === 'light' || (cfg.mode === 'auto' && hr >= 8 && hr < 18) ? 1 : 0;
        let f = this.skyFx;
        f.set('uRes', W, H); f.set('uTwk', t % 3600); f.set('uRot', (2 * Math.PI * t / (6 * 3600)) % (2 * Math.PI)); f.set('uLight', light);
        for (let i = 0; i < 3; i++) { let wrap = 4096 * LAYER_CELL[i]; f.set('uCam' + i, (t * LAYER_SPEED[i]) % wrap, (t * LAYER_SPEED[i] * .37) % wrap); }
        let nw = 256 * Math.hypot(W, H) * .35; f.set('uNeb', (t * 1.2) % nw, (t * .5) % nw);
        cols.forEach((c, i) => f.set('uP' + i, ...c));
        let win = Math.floor(t / 120), mt = -1;
        if (hash01(win, seed, 1) < .25) {
            mt = (t - (win * 120 + hash01(win, seed, 2) * 110)) / 1.4;
            if (mt >= 0 && mt <= 1) { let a = .3 + hash01(win, seed, 3) * 1.2; f.set('uMet', hash01(win, seed, 4) * W, hash01(win, seed, 5) * H * .5, Math.cos(a), Math.sin(a)); }
            else mt = -1;
        }
        f.set('uMetT', mt);
        this.sky.queue_redraw();
        // real galaxies
        let pool = this._pool || [], gs = pool.length ? this.galaxies(t, pool, seed) : [];
        this.gals.forEach((a, i) => {
            let g = gs[i];
            if (!g || g.alpha <= 0) { a.visible = false; return; }
            try { if (a._path !== g.path) { a.set_content(this.image(g.path)); a._path = g.path; } } catch (e) { a.visible = false; return; }
            a.set_size(g.size, g.size); a.set_position(g.cx - g.size / 2, g.cy - g.size / 2);
            a.rotation_angle_z = g.spin; a.visible = true;
            a._fx.set('uA', g.alpha); a._fx.set('uSwirl', .35 * Math.sin(2 * Math.PI * t / 900));
            a._fx.set('uTintAmt', cfg.palette === 'natural' ? 0 : .45); a._fx.set('uLight', light); a._fx.set('uP0', ...cols[0]);
            a.queue_redraw();
        });
    }

    destroy() {
        if (this.timer) GLib.source_remove(this.timer);
        if (this.poll) GLib.source_remove(this.poll);
        if (this.fetch) GLib.source_remove(this.fetch);
        if (this._sizeId) global.display.disconnect(this._sizeId);
        this.group.destroy(); this.images = {};
    }
}

let wall = null;
function init(metadata) { }
function enable() { try { wall = new Stellara(); global.__stellara = wall; } catch (e) { global.logError('Stellara failed: ' + e + '\n' + e.stack); } }
function disable() { if (wall) { wall.destroy(); wall = null; } }
