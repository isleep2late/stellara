#!/usr/bin/env python3
"""Stellara Live – a truly animated galaxy wallpaper for Linux (X11), drawn on the GPU.

Stars drift continuously in parallax layers while the sky slowly turns; real NASA galaxy photos
glide across the sky, spinning as they go; new galaxies drift in from the edge instead of
swapping; meteors streak by now and then. Everything is a function of the clock, so it never loops.

Energy: all drawing happens in one fragment shader on the GPU. 30 fps on AC, 10 fps on battery,
0 fps while the screen is locked.  Settings: ~/.stellara/config.json (palette, mode, fps_ac, fps_battery).
Needs: Python 3, GTK 3 (PyGObject), Pillow, OpenGL 3.3 – all preinstalled on Linux Mint/Ubuntu.
"""
import ctypes, json, math, sys, time
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0")
from gi.repository import Gtk, Gdk, GLib
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stellara as S  # shared palettes, photo pool, hashing, power helpers

GL = ctypes.CDLL("libGL.so.1")
GL_FRAGMENT_SHADER, GL_VERTEX_SHADER = 0x8B30, 0x8B31
GL_COMPILE_STATUS, GL_LINK_STATUS = 0x8B81, 0x8B82
GL_TEXTURE_2D, GL_RGB, GL_UNSIGNED_BYTE, GL_TEXTURE0 = 0x0DE1, 0x1907, 0x1401, 0x84C0
GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER, GL_LINEAR, GL_LINEAR_MIPMAP_LINEAR = 0x2801, 0x2800, 0x2601, 0x2703
GL_TEXTURE_WRAP_S, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE, GL_TRIANGLES, GL_UNPACK_ALIGNMENT = 0x2802, 0x2803, 0x812F, 0x0004, 0x0CF5
for name, res, args in [("glCreateShader", ctypes.c_uint, [ctypes.c_uint]), ("glCreateProgram", ctypes.c_uint, []),
                        ("glGetUniformLocation", ctypes.c_int, [ctypes.c_uint, ctypes.c_char_p])]:
    getattr(GL, name).restype = res; getattr(GL, name).argtypes = args
for name in ("glUniform1f", "glUniform2f", "glUniform3f", "glUniform4f"):
    n = int(name[-2]); getattr(GL, name).argtypes = [ctypes.c_int] + [ctypes.c_float] * n

VERT = b"""#version 330 core
const vec2 P[3] = vec2[3](vec2(-1.,-1.), vec2(3.,-1.), vec2(-1.,3.));
void main(){ gl_Position = vec4(P[gl_VertexID], 0., 1.); }"""

FRAG = b"""#version 330 core
out vec4 o;
uniform vec2 uRes; uniform float uTwk, uRot, uLight, uTintAmt;
uniform vec2 uCam0, uCam1, uCam2, uNeb;
uniform vec3 uP0, uP1, uP2;
uniform vec4 uG0, uG1, uG2;        // galaxy centre xy (px), size (px), angle
uniform vec3 uGA;                  // galaxy alphas
uniform float uSwirl;
uniform sampler2D uT0, uT1, uT2;
uniform vec4 uMet; uniform float uMetT;   // meteor start xy, dir xy ; progress 0..1 (<0 none)
const float TAU = 6.2831853;

float h12(vec2 p){ p = mod(p, 4096.); vec3 q = fract(vec3(p.xyx) * .1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
vec2  h22(vec2 p){ p = mod(p, 4096.); vec3 q = fract(vec3(p.xyx) * vec3(.1031,.1030,.0973)); q += dot(q, q.yzx + 33.33); return fract((q.xx + q.yz) * q.zy); }
float vnoise(vec2 p){ vec2 i = floor(p), f = fract(p); f = f*f*(3.-2.*f);
  return mix(mix(h12(mod(i,256.)), h12(mod(i+vec2(1,0),256.)), f.x), mix(h12(mod(i+vec2(0,1),256.)), h12(mod(i+vec2(1,1),256.)), f.x), f.y); }
float fbm(vec2 p){ float a = .5, s = 0.; for (int i = 0; i < 5; i++){ s += a * vnoise(p); p = p * 2.03 + 17.; a *= .5; } return s; }
mat2 rot(float a){ float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }

vec3 pal(float k){ return k < .33 ? uP0 : (k < .66 ? uP1 : uP2); }

vec3 stars(vec2 px, float cs, float dens, float big){
  vec2 p = px / cs, c = floor(p); vec3 acc = vec3(0);
  for (int y = -1; y <= 1; y++) for (int x = -1; x <= 1; x++){
    vec2 id = c + vec2(x, y);
    if (h12(id + 3.1) > dens) continue;
    vec2 sp = id + .15 + .7 * h22(id);
    vec2 d = (p - sp) * cs;
    float mag = pow(h12(id + 7.7), 7.) * big;
    float k = floor(10. + 30. * h12(id + 1.9));             // integer cycles per hour -> seamless wrap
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

vec4 galaxy(vec2 frag, vec4 g, sampler2D tex, float a){
  if (a <= 0.) return vec4(0);
  vec2 q = (frag - g.xy) / g.z;                  // -0.5..0.5 across the photo
  float r = length(q);
  if (r > .5) return vec4(0);
  q = rot(g.w + uSwirl * (.5 - r)) * q;            // rigid spin + gentle differential "breathing"
  vec3 c = texture(tex, q + .5).rgb;
  c = max(c - .05, 0.) * 1.06;                    // true-black sky
  float l = dot(c, vec3(.3, .59, .11));
  c = mix(c, l * mix(uP0, vec3(1.), .3) * 1.25, uTintAmt);
  float m = smoothstep(.5, .32, r) * a;
  return vec4(c * m, clamp(l * 3., 0., 1.) * m);
}

void main(){
  vec2 frag = gl_FragCoord.xy, ctr = uRes * .5;
  float diag = length(uRes);
  vec2 uv = rot(uRot) * (frag - ctr);
  // sky
  vec3 sky = mix(mix(vec3(10., 8., 28.) / 255., uP2, .25), vec3(3., 4., 12.) / 255., frag.y / uRes.y);
  // nebula clouds drifting slowly
  vec2 np = (uv + uNeb) / (diag * .35);
  float n1 = fbm(np), n2 = fbm(np * 1.7 + 5.);
  sky += (uP0 * smoothstep(.45, .85, n1) * .22 + uP1 * smoothstep(.5, .9, n2) * .16);
  // real galaxies
  vec4 g0 = galaxy(frag, uG0, uT0, uGA.x), g1 = galaxy(frag, uG1, uT1, uGA.y), g2 = galaxy(frag, uG2, uT2, uGA.z);
  float gm = clamp(g0.a + g1.a + g2.a, 0., 1.);
  vec3 col = sky * (1. - .7 * gm) + g0.rgb + g1.rgb + g2.rgb;
  // three parallax star layers drifting at different speeds
  vec3 st = stars(uv + uCam0, 9., .30, .5) * .55 + stars(uv + uCam1, 22., .40, .8) + stars(uv + uCam2, 55., .55, 1.);
  col += st * (1. - .8 * gm);
  // meteor
  if (uMetT >= 0.){
    vec2 a = uMet.xy + uMet.zw * diag * .25 * uMetT, b = a - uMet.zw * diag * .12;
    vec2 pa = frag - b, ba = a - b; float hh = clamp(dot(pa, ba) / dot(ba, ba), 0., 1.);
    float d = length(pa - ba * hh);
    col += mix(uP1, vec3(1.), hh) * exp(-d * d / 2.5) * hh * sin(3.14159 * uMetT) * 1.6;
  }
  // light mode: pastel daylight veil (screen)
  vec3 veil = mix(mix(vec3(.75, .75, .82), uP0, .35), mix(vec3(.69, .69, .75), uP1, .45), frag.y / uRes.y) * .78;
  col = mix(col, 1. - (1. - col) * (1. - veil), uLight);
  o = vec4(col, 1.);
}"""

GAL_SLOT, GAL_LIFE = 90 * 60, 3      # a galaxy enters every 90 min and takes 4.5 h to cross the sky
SPIN = 40 * 60                       # one full turn every 40 min
LAYER_SPEED = (2.0, 4.5, 9.0)        # px/s for far / mid / near stars (parallax)


def hexf(h):
    return tuple(c / 255 for c in S.hexrgb(h))


class Wallpaper:
    def __init__(self, monitor):
        self.cfg = S.load_cfg(); self.textures = {}; self.prog = None; self.fps = 30
        self._ulocs = {}; self._pool, self._pool_t = [], -1e9; self._gal_cache = {}
        g = monitor.get_geometry(); self.scale = monitor.get_scale_factor()
        w = self.win = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
        w.set_type_hint(Gdk.WindowTypeHint.DESKTOP); w.set_decorated(False); w.set_skip_taskbar_hint(True)
        w.set_skip_pager_hint(True); w.set_keep_below(True); w.stick(); w.set_accept_focus(False)
        w.move(g.x, g.y); w.set_default_size(g.width, g.height); w.set_title("Stellara Live")
        self.area = Gtk.GLArea(); self.area.set_required_version(3, 3); self.area.set_has_depth_buffer(False)
        self.area.connect("realize", self.on_realize); self.area.connect("render", self.on_render)
        w.add(self.area); w.show_all()
        self.schedule()

    # ---------------------------------------------------------------- GL setup
    def on_realize(self, area):
        area.make_current()
        if area.get_error():
            print("Stellara Live: no OpenGL 3.3 –", area.get_error()); Gtk.main_quit(); return
        def shader(kind, src):
            s = GL.glCreateShader(kind); arr = ctypes.c_char_p(src)
            GL.glShaderSource(s, 1, ctypes.byref(arr), None); GL.glCompileShader(s)
            ok = ctypes.c_int(); GL.glGetShaderiv(s, GL_COMPILE_STATUS, ctypes.byref(ok))
            if not ok.value:
                buf = ctypes.create_string_buffer(4096); GL.glGetShaderInfoLog(s, 4096, None, buf); raise RuntimeError(buf.value.decode())
            return s
        p = GL.glCreateProgram()
        GL.glAttachShader(p, shader(GL_VERTEX_SHADER, VERT)); GL.glAttachShader(p, shader(GL_FRAGMENT_SHADER, FRAG)); GL.glLinkProgram(p)
        ok = ctypes.c_int(); GL.glGetProgramiv(p, GL_LINK_STATUS, ctypes.byref(ok))
        if not ok.value:
            raise RuntimeError("link failed")
        self.prog = p; vao = ctypes.c_uint(); GL.glGenVertexArrays(1, ctypes.byref(vao)); GL.glBindVertexArray(vao)
        GL.glUseProgram(p)
        for i in range(3):
            GL.glUniform1i(self.u(f"uT{i}"), i)

    def u(self, name):
        loc = self._ulocs.get(name)
        if loc is None:
            loc = self._ulocs[name] = GL.glGetUniformLocation(self.prog, name.encode())
        return loc

    def pool(self, t):
        if t - self._pool_t > 120:  # re-scan the photo folders every 2 min, not every frame
            self._pool, self._pool_t = S.photo_pool(), t
        return self._pool

    def texture(self, unit, path):
        """Upload a photo (recentred on its galaxy, square, ≤2048 px) to texture unit `unit`."""
        if self.textures.get(unit, (None,))[0] == path:
            return
        im, (fx, fy) = S._load(path)
        side = max(im.size); sq = Image.new("RGB", (side, side))
        sq.paste(im, (int(side / 2 - fx * im.width), int(side / 2 - fy * im.height)))
        sq = sq.resize((min(side, 2048),) * 2, Image.LANCZOS).transpose(Image.FLIP_TOP_BOTTOM)
        data = sq.tobytes()
        tid = self.textures.get(unit, (None, None))[1]
        if tid is None:
            t = ctypes.c_uint(); GL.glGenTextures(1, ctypes.byref(t)); tid = t.value
        GL.glActiveTexture(GL_TEXTURE0 + unit); GL.glBindTexture(GL_TEXTURE_2D, tid)
        GL.glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        GL.glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB, sq.width, sq.height, 0, GL_RGB, GL_UNSIGNED_BYTE, data)
        GL.glGenerateMipmap(GL_TEXTURE_2D)
        for k, v in ((GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR), (GL_TEXTURE_MAG_FILTER, GL_LINEAR),
                     (GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE), (GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE)):
            GL.glTexParameteri(GL_TEXTURE_2D, k, v)
        self.textures[unit] = (path, tid)

    # ---------------------------------------------------------------- per-frame state (double precision on the CPU)
    def galaxies(self, t, W, H, pool, seed):
        """Galaxy k enters at k*SLOT and crosses the sky in GAL_LIFE slots. Returns [(path, cx, cy, size, angle, alpha)]."""
        out, k0, diag = [], int(t // GAL_SLOT), math.hypot(W, H)
        for k in range(k0 - GAL_LIFE + 1, k0 + 1):
            h = lambda i: S.hash01(k, seed, 700 + i)
            age = (t - k * GAL_SLOT) / (GAL_SLOT * GAL_LIFE)
            n = len(pool); key = (k // n, n)
            if key not in self._gal_cache:
                self._gal_cache = {key: sorted(range(n), key=lambda i: S.hash01(k // n, seed, i))} | self._gal_cache
            order = self._gal_cache[key]
            ang = h(0) * 2 * math.pi; off = (h(1) - .5) * .5 * min(W, H)            # path direction, sideways offset
            dx, dy = math.cos(ang), math.sin(ang); R = diag * .62
            cx = W / 2 + dx * R * (2 * age - 1) - dy * off; cy = H / 2 + dy * R * (2 * age - 1) + dx * off
            size = min(W, H) * (.55 + .4 * h(2))
            spin = (1 if h(3) < .5 else -1) * 2 * math.pi * (t % SPIN) / SPIN + h(4) * 6.28
            out.append((pool[order[k % n]], cx, cy, size, spin, min(1, age * 8, (1 - age) * 8)))
        return out

    def on_render(self, area, ctx):
        if self.prog is None:
            return True
        t = time.time(); W, H = area.get_allocated_width() * self.scale, area.get_allocated_height() * self.scale
        cfg = self.cfg; seed = cfg.get("seed", 7)
        cols = [hexf(c) for c in S.PALETTES.get(cfg["palette"], S.PALETTES["natural"])]
        light = cfg["mode"] == "light" or (cfg["mode"] == "auto" and 8 <= time.localtime(t).tm_hour < 18)
        GL.glViewport(0, 0, int(W), int(H)); GL.glUseProgram(self.prog)
        GL.glUniform2f(self.u("uRes"), W, H)
        GL.glUniform1f(self.u("uTwk"), t % 3600)
        GL.glUniform1f(self.u("uRot"), (2 * math.pi * t / (6 * 3600)) % (2 * math.pi))   # sky turns once per 6 h
        GL.glUniform1f(self.u("uLight"), 1.0 if light else 0.0)
        GL.glUniform1f(self.u("uTintAmt"), 0.0 if cfg["palette"] == "natural" else .45)
        for i, (sp, cs) in enumerate(zip(LAYER_SPEED, (9., 22., 55.))):
            wrap = 4096 * cs                                         # hash lattice period → seamless wrap
            GL.glUniform2f(self.u(f"uCam{i}"), (t * sp) % wrap, (t * sp * .37) % wrap)
        GL.glUniform2f(self.u("uNeb"), (t * 1.2) % (256 * math.hypot(W, H) * .35), (t * .5) % (256 * math.hypot(W, H) * .35))
        for i, c in enumerate(cols):
            GL.glUniform3f(self.u(f"uP{i}"), *c)
        pool = self.pool(t); alphas = [0., 0., 0.]
        GL.glUniform1f(self.u("uSwirl"), .35 * math.sin(2 * math.pi * t / 900))
        if pool:
            for i, (path, cx, cy, size, ang, a) in enumerate(self.galaxies(t, W, H, pool, seed)):
                self.texture(i, path); alphas[i] = a
                GL.glUniform4f(self.u(f"uG{i}"), cx, H - cy, size, ang)
            for i in range(3):
                GL.glActiveTexture(GL_TEXTURE0 + i); GL.glBindTexture(GL_TEXTURE_2D, self.textures.get(i, (0, 0))[1])
        GL.glUniform3f(self.u("uGA"), *alphas)
        # meteors: each 2-minute window has a 25 % chance of one 1.4-second streak
        win = int(t // 120); mt = -1.0
        if S.hash01(win, seed, 1) < .25:
            start = win * 120 + S.hash01(win, seed, 2) * 110; mt = (t - start) / 1.4
            if 0 <= mt <= 1:
                a = .3 + S.hash01(win, seed, 3) * 1.2
                GL.glUniform4f(self.u("uMet"), S.hash01(win, seed, 4) * W, H - S.hash01(win, seed, 5) * H * .5, math.cos(a), -math.sin(a))
            else:
                mt = -1.0
        GL.glUniform1f(self.u("uMetT"), mt)
        GL.glDrawArrays(GL_TRIANGLES, 0, 3)
        return True

    # ---------------------------------------------------------------- pacing (the energy budget)
    def schedule(self):
        locked = S.screen_locked(); batt = S.on_battery()
        self.cfg = S.load_cfg()
        self.fps = 0 if locked else (self.cfg.get("fps_battery", 10) if batt else self.cfg.get("fps_ac", 30))
        if getattr(self, "tick_id", None):
            GLib.source_remove(self.tick_id); self.tick_id = None
        if self.fps:
            self.tick_id = GLib.timeout_add(int(1000 / self.fps), self.tick)
        GLib.timeout_add_seconds(15, self.reschedule)   # re-check power / lock state

    def reschedule(self):
        self.schedule(); return False

    def tick(self):
        self.area.queue_render(); return True


def main():
    import os
    if "cinnamon" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower():
        # Cinnamon keeps desktop icons in their own bottom window, which a desktop-type window would cover.
        # Use the Cinnamon extension instead – it draws inside Cinnamon's own background layer.
        print("On Cinnamon, use the Stellara extension instead:\n"
              "  ln -sfn ~/stellara/desktop/cinnamon/stellara@stellara ~/.local/share/cinnamon/extensions/\n"
              "  then enable 'Stellara Live Wallpaper' in System Settings > Extensions.")
        return
    GLib.set_prgname("stellara"); Gdk.set_program_class("stellara")
    disp = Gdk.Display.get_default()
    walls = [Wallpaper(disp.get_monitor(i)) for i in range(disp.get_n_monitors())]
    # fetch new photos in the background every 6 h (no-op offline)
    def net():
        import threading; threading.Thread(target=S.refresh_cache, daemon=True).start(); return True
    net(); GLib.timeout_add_seconds(6 * 3600, net)
    Gtk.main()


if __name__ == "__main__":
    main()
