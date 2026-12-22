"""The Roads tool in the 3D view (1.63): draw, connect, raise and reshape roads, bridges, railways and interchanges.
Drafts never touch a node parameter; Enter or Apply writes them."""
import bisect
import collections
import math
RW_FAMILY = dict(Road="Road", Rail="Rail", Highway="Highway", Expressway="Highway", Viaduct="Highway", Bridge="Highway")  # else Ramp
RW_START = dict(  # what choosing a type sets; everything else keeps its value
    Road=dict(kind="Road", lanes=1, lane=3.6, shoulder=2.4, one_way=False, grade=8., radius=30., barrier=False, signs=False,
              lights=True, paint=True, rails=True),
    Highway=dict(kind="Highway", lanes=2, lane=3.6, shoulder=1.5, one_way=False, grade=6., radius=90., barrier=True, signs=True,
                 lights=True, paint=True, rails=True),
    Ramp=dict(kind="Direct", lanes=1, lane=3.6, shoulder=1., one_way=True, grade=7., radius=55., barrier=False, signs=False,
              lights=True, paint=True, rails=True),
    Rail=dict(kind="Rail", lanes=1, lane=4.4, shoulder=.6, one_way=True, grade=3.5, radius=150., barrier=False, signs=False,
              lights=False, paint=False, rails=False))
RW_COLORS = dict(rwAsphalt=(.20, .21, .24), rwWeathered=(.33, .30, .26), ballast=(.40, .37, .33), concrete=(.66, .65, .62),
                 metal=(.45, .52, .60), rwWhite=(.92, .91, .84), rwGold=(.98, .70, .15), rwGreen=(.05, .35, .22),
                 rwLamp=(1., .9, .6))
RW_BOX = np.array([[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [1, 5, 7, 3], [3, 7, 6, 2], [2, 6, 4, 0]])


if QtCore is not None:
    class RoadHud:
        """One panel for streets, highways, ramps, railways, their bridges and whole interchanges."""
        def __init__(self, state):
            self.state, self.m, self.parent = state, state._m(), state.hud.parent
            self.shown, self.busy, self.serial, self.ix = False, True, None, None
            self.preview, self.marks, self.ground, self.eye = [], [], None, None
            self.rows, self.roads, self.widths, self.faces = {}, {}, {}, None
            self.given = False  # the next height was set by hand, not taken from the road snapped to
            self.next, self.typed, self.type, self.op, self.hot = 0., "", "Road", "Draw", None
            self.frame = ZW.QFrame(self.parent)
            self.frame.setObjectName("zside")
            self.frame.setStyleSheet(ZCSS+"""
                QPushButton {text-align:center; padding:4px 5px;}
                QLabel#metric {color:#ffc66c;font-weight:bold;}
                QTabWidget::pane {border:none;}
                QTabBar::tab {background:#2b2219;color:#ecd2a7;padding:5px;}
                QTabBar::tab:selected {background:#754918;color:#ffdd91;}
            """)
            self.label = ZW.QLabel(self.parent)  # length, height and grade beside the cursor
            self.label.setAttribute(ZQ.WA_TransparentForMouseEvents)
            self.label.setStyleSheet("background:rgba(20,22,25,215);color:#ffe0a0;border-radius:4px;padding:4px 7px;font-weight:bold;")
            self.label.hide()
            v = ZW.QVBoxLayout(self.frame)
            v.setContentsMargins(10, 9, 10, 9)
            v.setSpacing(5)

            def row():
                h = ZW.QHBoxLayout()
                h.setSpacing(4)
                v.addLayout(h)
                return h

            def button(h, text, fn, tip=""):
                b = ZW.QPushButton(text)
                b.setFocusPolicy(ZQ.NoFocus)
                b.setToolTip(tip)
                b.clicked.connect(lambda checked=False: fn())
                h.addWidget(b)
                return b
            h = row()
            title = ZW.QLabel("ROADS")
            title.setObjectName("section")
            h.addWidget(title, 1)
            button(h, "Shore", self.leave, "Draw a coast line instead")
            h = row()
            self.types = {}
            for i, text in enumerate(RW_START):
                self.types[text] = b = button(h, text, lambda t=text: self.kind(t), "Key %d" % (i+1))
                b.setCheckable(True)
            h = row()
            self.actions = {}
            for text, tip in (("Draw", "Click points in the view"), ("Edit", "Click a road to change it"),
                              ("Interchange", "Place one, or click one to move, turn or raise it")):
                self.actions[text] = b = button(h, text, lambda t=text: self.tool(t), tip)
                b.setCheckable(True)
            self.help = ZW.QLabel()
            self.help.setWordWrap(True)
            v.addWidget(self.help)
            self.fields, self.labels = {}, {}
            self.tabs = tabs = ZW.QTabWidget()
            v.addWidget(tabs, 1)

            def page(label):
                scroll = ZW.QScrollArea()
                scroll.setWidgetResizable(True)
                scroll.setHorizontalScrollBarPolicy(ZQ.ScrollBarAlwaysOff)
                body = ZW.QWidget()
                body.setObjectName("zcontent")
                layout = ZW.QFormLayout(body)
                layout.setContentsMargins(2, 6, 6, 4)
                layout.setFieldGrowthPolicy(ZW.QFormLayout.AllNonFixedFieldsGrow)
                scroll.setWidget(body)
                tabs.addTab(scroll, label)
                return layout

            def field(k, label, choices=None, value=None, limits=None):
                if value is None:
                    value = self.m.RW_DEFAULT[k]
                if choices:
                    ctrl = ZW.QComboBox()
                    ctrl.addItems(choices)
                    ctrl.setCurrentText(value)
                    signal = ctrl.currentTextChanged
                elif isinstance(value, bool):
                    ctrl = ZW.QCheckBox()
                    ctrl.setChecked(value)
                    signal = ctrl.toggled
                else:
                    ctrl = ZW.QSpinBox() if isinstance(value, int) else ZW.QDoubleSpinBox()
                    ctrl.setRange(*(limits or self.m.RW_LIMITS[k]))
                    ctrl.setValue(value)
                    ctrl.setKeyboardTracking(False)
                    if not isinstance(value, int):
                        ctrl.setSingleStep(.1 if k in ("lane", "bank", "smooth", "thickness", "shoulder") else 1.)
                    signal = ctrl.valueChanged
                signal.connect(lambda val, key=k: self.change(key, val))
                ctrl.setMinimumWidth(95)
                self.labels[k] = ZW.QLabel(label)
                layout.addRow(self.labels[k], ctrl)
                self.fields[k] = ctrl
            far = (-1000000., 1000000.)
            layout = page("Road")
            field("height", "Next point · m", value=0., limits=(0., 60.))
            field("step", "Page Up / Down · m", value=2., limits=(.1, 20.))
            field("lanes", "Lanes per direction")
            for k, t in (("one_way", "One way"), ("lane", "Lane width · m"), ("shoulder", "Shoulder · m"), ("grade", "Grade limit · %"),
                         ("radius", "Turn radius · m"), ("smooth", "Smoothing"), ("bank", "Bank · °"), ("clearance", "Min clearance · m")):
                field(k, t)
            field("profile", "Height profile", ("Manual", "Approaches", "Level"), "Manual")
            field("elevation", "Deck of the profile · m")
            field("snap", "Snap · m", value=12., limits=(0., 200.))
            layout = page("Bridge")
            self.where = ZW.QLabel()
            layout.addRow(self.where)
            field("style", "Structure", self.m.RW_STYLES, "Automatic")
            field("rise", "Rise · m (0 auto)", value=0., limits=(0., 150.))
            for k, t in (("thickness", "Deck depth · m"), ("spacing", "Pier spacing · m")):
                field(k, t)
            button(layout, "Use everywhere", self.same, "The whole road gets this structure")
            button(layout, "Automatic piers", self.auto_piers, "Forget the piers moved or removed by hand")
            layout = page("Point")
            field("index", "Point", value=1, limits=(1, 5000))
            for k, t in (("x", "East · m"), ("z", "South · m"), ("y", "Height · m"), ("long", "Length to it · m"),
                         ("tx", "Tangent east"), ("tz", "Tangent south")):
                field(k, t, value=0., limits=(0., 60.) if k == "y" else (0., 1000000.) if k == "long" else far)
            button(layout, "Automatic tangent", self.auto)
            button(layout, "Insert after", self.insert)
            button(layout, "Remove point", self.pop)
            button(layout, "Detach this end", self.detach)
            layout = page("Interchange")
            field("preset", "Preset", self.m.RW_PRESETS)
            for k, t, lim in (("cx", "East · m", far), ("cz", "South · m", far), ("lift", "Raise · m", (-60., 60.)),
                              ("yaw", "Rotation · °", (-360., 360.))):
                field(k, t, value=0., limits=lim)
            for k, t in (("reach", "Arm length · m"), ("angle", "Entry angle · °"), ("merge", "Merge length · m")):
                field(k, t)
            self.turns = []
            for label in ("East", "South", "West", "North"):
                h = ZW.QHBoxLayout()
                for turn in ("Right", "Left"):
                    check = ZW.QCheckBox(turn)
                    check.setChecked(True)
                    check.toggled.connect(lambda *_: self.refresh())
                    self.turns.append(check)
                    h.addWidget(check)
                layout.addRow(label+" · Custom", h)
            layout = page("Finish")
            field("surface", "Surface", self.m.RW_SURFACES)
            for k, t in (("rails", "Guardrails"), ("barrier", "Median barrier"), ("lights", "Lighting"), ("signs", "Overhead signs"),
                         ("paint", "Markings")):
                field(k, t)
            self.stats = ZW.QLabel()
            self.stats.setWordWrap(True)
            self.stats.setObjectName("metric")
            v.addWidget(self.stats)
            h = row()
            button(h, "Reset", self.reset)
            self.remove = button(h, "Remove", self.delete)
            self.apply = button(h, "Apply", self.commit)
            self.apply.setObjectName("apply")
            self.busy = False
            self.reset()
            self.sync(state._index())
            self.kind("Road")
            self.tool("Draw")

        # ----- fields
        def val(self, k):
            f = self.fields[k]
            if isinstance(f, ZW.QComboBox):
                return f.currentText()
            return f.isChecked() if isinstance(f, ZW.QCheckBox) else f.value()

        def set(self, k, v):
            f = self.fields[k]
            old = f.blockSignals(True)
            if isinstance(f, ZW.QComboBox):
                f.setCurrentText(v)
            elif isinstance(f, ZW.QCheckBox):
                f.setChecked(v)
            else:
                f.setValue(v)
            f.blockSignals(old)

        @property
        def next(self):
            """Height of the next point, metres above the ground."""
            return self._next

        @next.setter
        def next(self, v):
            self._next = min(60., max(0., round(v, 2)))
            if getattr(self, "fields", None):
                self.set("height", self._next)

        def options(self):
            o = {k: self.val(k) for k in self.m.RW_DEFAULT if k in self.fields}
            o["kind"] = self.roadkind
            o["turns"] = sum(1 << i for i, b in enumerate(self.turns) if b.isChecked())
            if self.keep:  # what an older road carries and the panel does not show
                o = dict(self.keep, **o)
            return o

        # ----- the last build
        def sync(self, ix):
            if ix is None or ix["serial"] == self.serial:
                return
            self.ix, self.serial = ix, ix["serial"]
            self.rows = {r["id"]: r for r in self.state._authored()["roads"]}
            self.roads, self.widths, self.lanes, self.kinds = {}, {}, {}, {}
            names, at, A, B, F, G = [], collections.defaultdict(list), [], [], [], []
            for k, pts, w, *rest in ix["roads"]:
                if k not in ix["road_profiles"]:
                    continue
                ys, world, _, lanes = ix["road_profiles"][k]
                line = [[p[0], p[2], y] for p, y in zip(world, ys)]
                if len(line) < 2:
                    continue
                self.roads[k], self.widths[k], self.lanes[k] = line, w, lanes
                self.kinds[k] = rest[4] if len(rest) > 4 else ""
                s = self.m.rw_lengths(line)
                L = max(s[-1], 1e-6)
                A.append(np.asarray(world[:-1], float))
                B.append(np.asarray(world[1:], float))
                F.append(np.stack((np.asarray(s[:-1])/L, np.asarray(s[1:])/L, np.full(len(s)-1, len(names)), np.asarray(ys[:-1]),
                                   np.asarray(ys[1:])), 1))
                for j, p in enumerate(line):
                    at[round(p[0], 2), round(p[1], 2)].append((k, s[j]/L, p[2]))
                names.append(k)
                q = np.asarray(line)[:, :2]
                G.append((*q.min(0), *q.max(0)))
            self.names = names
            self.box = np.array(G).reshape(-1, 4)
            self.sa, self.sb = np.vstack(A or [np.zeros((0, 3))]), np.vstack(B or [np.zeros((0, 3))])
            self.sf = np.vstack(F or [np.zeros((0, 5))])
            self.half = np.array([self.widths[k]*.5 for k in names])[self.sf[:, 2].astype(int)] if names else np.zeros(0)
            self.nodes = [(k, v) for k, v in at.items() if len({r[0] for r in v}) > 1 or any(r[1] in (0., 1.) for r in v)]
            self.nxy = np.array([k for k, _ in self.nodes], float).reshape(-1, 2)
            self.ground = self.state._terrain()
            if self.ix.get("road_profiles") is not None and hasattr(self.m, "connection_data"):
                self.open = self.m.connection_data(ix)[1]

        def world(self, p):
            return (p[0], p[2]+(self.ground(p[0], p[1]) if self.ground else 0.), p[1])

        def layout(self):
            w, h = self.parent.width(), self.parent.height()
            top = 116 if h > 590 else 58
            self.frame.setGeometry(max(0, w-321), top, 310, max(240, min(h-top-32, 690)))

        def show(self, on):
            self.shown = on
            self.layout()
            self.frame.setVisible(on)
            if on:
                hud = self.state.hud
                for part in (hud.card, hud.info, hud.legend, hud.legend_btn):
                    part.hide()
                self.frame.raise_()
            else:
                self.label.hide()
            self.native()

        def close(self):
            self.show(False)
            for w in (self.label, self.frame):
                w.deleteLater()

        def leave(self):
            self.state.node.setParms(dict(ia_mode="road", ia_road_type="shore"))
            self.state._hud()

        # ----- tools
        def reset(self):
            self.controls, self.sections, self.ports, self.piers = [], [], [None, None], None
            self.preview, self.marks, self.members, self.keep = [], [], [], {}
            self.active, self.section, self.pier = -1, -1, -1
            self.editing, self.replace, self.group, self.center = None, "", "", None
            self.drag, self.snap, self.typed, self.hot, self.hosts = None, None, "", None, None
            self.label.hide()
            if not self.given:
                self.next = 0.
            for k in ("lift", "yaw"):
                self.set(k, 0.)
            self.presets(True)
            self.refresh()

        def presets(self, on):
            """The preset shapes a new interchange only."""
            for w in [self.fields[k] for k in ("preset", "reach", "angle", "merge")]+self.turns:
                w.setEnabled(on)

        def unfocus(self):
            """Keys go to the view again after a click in the panel: a focused field would take Page Up / Down and the digits."""
            w = ZW.QApplication.focusWidget()
            if w is not None and self.frame.isAncestorOf(w):
                w.clearFocus()

        def kind(self, t):
            """Choose Road, Highway, Ramp or Rail: for the next road, or for the one being edited."""
            self.type, self.roadkind = t, RW_START[t]["kind"]
            for k, b in self.types.items():
                b.setChecked(k == t)
            for k, v in RW_START[t].items():
                if k in self.fields:
                    self.set(k, v)
            self.labels["lanes"].setText({"Rail": "Tracks", "Ramp": "Lanes"}.get(t, "Lanes per direction"))
            self.labels["lane"].setText("Track spacing · m" if t == "Rail" else "Lane width · m")
            self.fields["one_way"].setEnabled(t in ("Road", "Highway"))
            if self.op == "Interchange":
                self.tool("Draw")
            self.refresh()

        def tool(self, name):
            self.op = name
            self.set("style", "Automatic")  # a new road does not take the bridge of the one edited last
            self.set("rise", 0.)
            for k, b in self.actions.items():
                b.setChecked(k == name)
            self.help.setText({
                "Draw": "Click points · Page Up / Down or Ctrl wheel: height · type a number: length · Shift: 15° · Enter builds",
                "Edit": "Click a road · drag points, their arrows (height) and piers · click a stretch to choose its bridge · "
                        "Ctrl click adds a point · Shift drag bends",
                "Interchange": "Click to place, or click one that is there · drag the centre, its arrow or the turn handle · Enter builds"}[name])
            self.tabs.setCurrentIndex(3 if name == "Interchange" else 0)
            self.reset()

        def change(self, k, v):
            if self.busy:
                return
            if k == "height":
                self._next, self.given = v, True
            elif k == "index" and self.controls:
                self.point(min(len(self.controls), v)-1)
            elif k in ("x", "z", "y", "tx", "tz") and 0 <= self.active < len(self.controls):
                self.manual()
                p = self.controls[self.active]
                if k in ("tx", "tz") and len(p) == 3:
                    p.extend([0., 0.])
                if k in ("x", "z") and self.active in (0, len(self.controls)-1):
                    self.ports[int(self.active > 0)] = None
                p[("x", "z", "y", "tx", "tz").index(k)] = v
            elif k == "long" and self.active > 0 and v > .1:
                p, q = self.controls[self.active-1], self.controls[self.active]
                u = self.m.rw_unit(q[0]-p[0], q[1]-p[1])
                q[:2] = [p[0]+u[0]*v, p[1]+u[1]*v]
                if self.active == len(self.controls)-1:
                    self.ports[1] = None
            elif k in ("style", "rise") and 0 <= self.section < len(self.sections):
                self.sections[self.section][k] = v
            elif k in ("cx", "cz") and self.center:
                self.center = [self.val("cx"), self.val("cz")]
            elif k == "profile" and v != "Manual" and self.op == "Edit":
                self.ports = [None, None]
            self.again()

        def manual(self):
            """Heights are set by hand from here on: keep the ones the profile gave."""
            if self.val("profile") != "Manual":
                if self.preview:
                    for p in self.controls:
                        p[2] = min(self.preview[0]["samples"], key=lambda q: math.dist(q[:2], p[:2]))[2]
                self.set("profile", "Manual")

        def point(self, i):
            self.active = i
            if 0 <= i < len(self.controls):
                self.set("index", i+1)
                p = self.controls[i]
                for k, v in zip(("x", "z", "y", "tx", "tz"), list(p)+[0., 0.]):
                    self.set(k, v)
                self.set("long", math.dist(p[:2], self.controls[i-1][:2]) if i else 0.)

        def pick_section(self, i):
            self.section = i
            if 0 <= i < len(self.sections):
                self.set("style", self.sections[i]["style"])
                self.set("rise", self.sections[i]["rise"])

        def same(self):
            for q in self.sections:
                q.update(style=self.val("style"), rise=self.val("rise"))
            self.refresh()

        def auto_piers(self):
            self.piers, self.pier = None, -1
            self.refresh()

        def auto(self):
            if 0 <= self.active < len(self.controls):
                del self.controls[self.active][3:]
                self.point(self.active)
                self.refresh()

        def insert(self, at=None):
            """A point after the active one, or at `at` = (index, [x, z, h])."""
            if len(self.controls) < 2:
                return
            i = min(max(self.active, 0), len(self.controls)-2)
            if at is None:
                p, q = self.controls[i:i+2]
                at = i+1, [(a+b)*.5 for a, b in zip(p[:3], q[:3])]
            self.controls.insert(at[0], list(at[1]))
            self.sections.insert(at[0], dict(self.sections[at[0]-1]))
            self.point(at[0])
            self.refresh()

        def detach(self):
            if self.controls and self.active in (0, len(self.controls)-1):
                self.ports[int(self.active > 0)] = None
                self.refresh()

        def pop(self):
            """Remove the active point (while drawing: the last one)."""
            if not self.controls:
                return
            i = self.active if self.op == "Edit" and self.active >= 0 else len(self.controls)-1
            if i in (0, len(self.controls)-1):
                self.ports[int(i > 0)] = None
            self.controls.pop(i)
            if self.sections:
                self.sections.pop(max(0, i-1))
            self.section = -1
            self.point(min(i, len(self.controls)-1))
            self.refresh()

        def lift(self, sign):
            """Page Up / Down, Ctrl wheel: raise the next point, the point being edited or the interchange."""
            d = sign*self.val("step")
            if self.op == "Interchange":
                self.set("lift", self.val("lift")+d)
            elif self.op == "Edit" and 0 <= self.active < len(self.controls):
                self.manual()
                p = self.controls[self.active]
                p[2] = min(60., max(0., round(p[2]+d, 2)))
                self.point(self.active)
            else:
                self.next += d
                self.given = True
            self.again()

        def key(self, key):
            """A key of the viewer; True when the tool used it."""
            low = key.lower()
            if low in ("pageup", "pagedown", "page_up", "page_down", "pgup", "pgdown"):
                self.lift(1 if "up" in low else -1)
                return True
            if self.op == "Draw" and self.controls and (key.isdigit() or key == "." and "." not in self.typed) and len(key) == 1:
                self.typed += key
                self.again()
                return True
            if key.isdigit() and 1 <= int(key) <= 5 and not self.controls:
                if key == "5":
                    self.tool("Interchange")
                else:
                    self.kind(list(RW_START)[int(key)-1])
                return True
            if low in ("enter", "return"):
                if self.typed and self.hot:
                    self.place(self.hot, None)
                    self.again()
                else:
                    self.commit()
                return True
            if low in ("backspace", "delete", "del"):
                if self.typed and low == "backspace":
                    self.typed = self.typed[:-1]
                    self.again()
                elif self.op == "Edit" and self.pier >= 0:
                    del self.piers[self.pier]
                    self.pier = -1
                    self.refresh()
                else:
                    self.pop()
                return True
            if low in ("esc", "escape"):
                if self.typed:
                    self.typed = ""
                    self.again()
                elif self.preview or self.controls or self.center:
                    self.reset()
                else:
                    return False
                return True
            return False

        def again(self):
            """Redo the last hover (a key changed the height or the length under a still mouse)."""
            if self.op == "Draw" and self.last:
                self.mouse("hover", *self.last)
            else:
                self.refresh()

        # ----- the mouse
        last = None

        def tol(self, q):
            return .013*math.dist(self.eye, q)

        def off(self, ray, q):
            """Distance of the point q from the ray."""
            return float(np.linalg.norm(np.cross(np.subtract(q, ray[0]), ray[1])))

        def near(self, ray, a, b, half=None):
            """The nearest of the segments a[i]-b[i] to the ray: (distance, index, position along it). With `half` widths, of
            the segments the ray goes through the one in front wins."""
            if not len(a):
                return float("inf"), 0, 0.
            o, d = np.asarray(ray[0], float), np.asarray(ray[1], float)
            u, v = a-o, b-o
            u, v = u-(u@d)[:, None]*d, v-(v@d)[:, None]*d
            e = v-u
            t = np.clip(-(u*e).sum(1)/np.maximum(1e-9, (e*e).sum(1)), 0., 1.)
            dist = np.linalg.norm(u+t[:, None]*e, axis=1)
            i = int(np.argmin(dist))
            if half is not None and dist[i] < half[i]:
                on = np.where(dist < half)[0]
                deep = (a[on]-o)@d
                front = on[deep < deep.min()+2.]
                i = int(front[np.argmin(dist[front])])
            return float(dist[i]), i, float(t[i])

        def under(self, ray):
            """The road under the mouse: (id, fraction, [x, z, height]) or None."""
            d, i, t = self.near(ray, self.sa, self.sb, self.half)
            if not np.isfinite(d):
                return None
            f = self.sf[i]
            k = self.names[int(f[2])]
            q = self.sa[i]+(self.sb[i]-self.sa[i])*t
            if d > max(self.widths[k]*.5, self.tol(q), self.val("snap")):
                return None
            return k, float(f[0]+t*(f[1]-f[0])), [float(q[0]), float(q[2]), float(f[3]+t*(f[4]-f[3]))]

        def find(self, p, ray, h):
            """What a point drawn here joins: dict(kind = road end / crossing / road, point, roads) or None. A road passing more
            than 2.5 m above or below the point drawn is crossed, not joined."""
            reach = self.val("snap")
            hit = self.under(ray) if reach else None
            if not hit or hit[0] in (self.editing, self.replace) or h is not None and abs(hit[2][2]-h) > 2.5:
                return None
            k, frac, q = hit
            if len(self.nxy):
                d = np.linalg.norm(self.nxy-q[:2], axis=1)
                for i in np.argsort(d)[:4]:
                    if d[i] > max(reach, self.widths[k]*.5):
                        break
                    rows = [r for r in self.nodes[i][1] if abs(r[2]-q[2]) < 1.5]
                    if k in [r[0] for r in rows]:
                        rows.sort(key=lambda r: r[0] != k)
                        return dict(kind="crossing" if len({r[0] for r in rows}) > 1 else "road end",
                                    point=[*map(float, self.nodes[i][0]), rows[0][2]], roads=[(r[0], r[1]) for r in rows])
            return dict(kind="road", point=q, roads=[(k, frac)])

        def aim(self, p, ray, mods):
            """Where the next point goes: a typed length, a road, 15 degree steps (Shift), the grid, or the ground itself."""
            last = self.controls[-1] if self.controls else None
            self.snap = None
            h = self.next
            if last and (self.typed.strip(".") or mods & ZQ.ShiftModifier):
                v = [p[0]-last[0], p[1]-last[1]]
                a, L = math.atan2(v[1], v[0]), math.hypot(*v)
                if mods & ZQ.ShiftModifier:
                    a = round(a/(math.pi/12))*math.pi/12
                if self.typed.strip("."):
                    L = float(self.typed)
                return [round(last[0]+L*math.cos(a), 3), round(last[1]+L*math.sin(a), 3), h]
            self.snap = self.find(p, ray, h if h and self.given else None)
            if self.snap:
                return list(self.snap["point"])
            if self.state.node.evalParm("ia_grid_snap"):
                c = self.state._cell()
                return [round(p[0]/c)*c, round(p[1]/c)*c, h]
            return [p[0], p[1], h]

        def link(self, snap, toward):
            """The attachment of an end to the road it snapped to, on the side of the road the new one lies on."""
            if not snap:
                return None
            k, frac = snap["roads"][0]
            if self.kinds.get(k) == "rail" or self.roadkind == "Rail":
                if (self.kinds.get(k) == "rail") != (self.roadkind == "Rail"):
                    return None  # a railway crosses a street, it does not merge into it
            _, u, _ = self.m.rw_station(self.roads[k], frac)
            v = self.m.rw_unit(toward[0]-snap["point"][0], toward[1]-snap["point"][1])
            cross = u[0]*v[1]-u[1]*v[0]
            sign = 1 if (cross if abs(cross) > .15 else u[0]*v[0]+u[1]*v[1]) >= 0 else -1
            back, forward = self.lanes[k][:2]
            if not back or not forward:
                sign = 1 if forward else -1
            return self.m.rw_link(k, frac, sign)

        def place(self, q, snap):
            if self.controls and math.dist(self.controls[-1][:2], q[:2]) < .5:
                return
            if self.controls:
                if self.ends[0] and not self.ports[0]:
                    self.ports[0] = self.link(self.ends[0], q)
                self.sections.append(dict(style=self.val("style"), rise=self.val("rise")))
                self.ports[1] = self.link(snap, self.controls[-1])
            else:
                self.ends = [snap, None]
            self.controls.append(list(q))
            if snap:
                self.next, self.given = q[2], False
            self.typed = ""
            self.point(len(self.controls)-1)

        ends = [None, None]

        def arrow(self, p):
            """The tip of the height arrow over a point; it keeps its size on screen."""
            x, y, z = self.world(p)
            return (x, y+max(3., .07*math.dist(self.eye or (x, y+200., z), (x, y, z))), z)

        def turn_point(self):
            t = math.radians(self.val("yaw"))
            r = min(200., self.val("reach")*.5)
            return [self.center[0]+r*math.cos(t), self.center[1]+r*math.sin(t), self.hub()]

        def hub(self):
            return max(0., self.val("lift"))

        def rise_at(self, ray, x, z):
            """Height on the vertical line through (x, z) nearest to the ray."""
            o, d = ray
            r = (o[0]-x, o[1], o[2]-z)
            b = d[1]
            return (r[1]-b*sum(i*j for i, j in zip(r, d)))/max(1e-6, 1-b*b)

        def mouse(self, phase, p, mods=0, pos=None, ray=None):
            """phase: start / drag / end / hover; p: (x, z) on the ground; pos: the cursor in the view, in Qt pixels; ray: world."""
            if not self.shown:
                return
            mods = mods or ZQ.NoModifier
            if ray is None:  # straight down
                ray = ((p[0], (self.ground(*p) if self.ground else 0.)+300., p[1]), (0., -1., 0.))
            self.eye = tuple(ray[0])
            if phase == "start" or self.op == "Draw" and self.controls:
                self.unfocus()
            if phase == "hover":
                self.last = (p, mods, pos, ray)
            if phase == "start":
                self.sync(self.state._index())
                self.last = (p, mods, pos, ray)
            self.pos = pos
            getattr(self, "_"+self.op.lower())(phase, p, mods, ray)
            if phase == "end":
                self.drag = None

        def _draw(self, phase, p, mods, ray):
            if phase in ("hover", "start"):
                self.hot = self.aim(p, ray, mods)
            if phase == "start":
                n = len(self.controls)
                self.place(self.hot, self.snap)
                self.drag = "handle" if len(self.controls) > n else None
            elif phase == "drag" and self.drag:
                q = self.controls[-1]
                if math.dist(p, q[:2]) > max(3., self.tol(self.world(q))):
                    q[3:] = [p[0]-q[0], p[1]-q[1]]
                    self.point(len(self.controls)-1)
            self.tell()
            self.refresh(self.hot if phase == "hover" and self.controls else None)

        def tell(self):
            """The label at the cursor: what the point joins, the length, height, grade and turn."""
            q, last = self.hot, self.controls[-1] if self.controls else None
            words = []
            if self.snap:
                words.append("Joins a "+self.snap["kind"])
            if last and q and math.dist(last[:2], q[:2]) > .01:
                L = math.dist(last[:2], q[:2])
                g = abs(q[2]-last[2])/L*100
                words.append("%s%d m" % ("= " if self.typed else "", round(L)) if L >= 10 else "%.1f m" % L)
                words.append("%.1f %%%s" % (g, "  too steep" if g > self.val("grade")+.05 else ""))
                if len(self.controls) > 1:
                    b = self.controls[-2]
                    a = math.degrees(math.atan2(q[1]-last[1], q[0]-last[0])-math.atan2(last[1]-b[1], last[0]-b[0]))
                    words.append("%.0f°" % abs((a+180) % 360-180))
                    total = sum(math.dist(i[:2], j[:2]) for i, j in zip(self.controls, self.controls[1:]))+L
                    words.append("total %d m" % round(total))
            if q and q[2]:
                words.append("▲ %.4g m" % q[2])
            self.say("   ".join(words))

        def say(self, text):
            self.label.setText(text)
            self.label.adjustSize()
            if text and getattr(self, "pos", None):
                self.label.move(int(min(self.pos[0]+18, self.parent.width()-self.label.width()-4)), int(max(4, self.pos[1]-34)))
                self.label.raise_()
            self.label.setVisible(bool(text and self.shown))

        def _edit(self, phase, p, mods, ray):
            if phase == "start":
                self.drag = self.grab(p, mods, ray)
            elif phase == "drag" and self.drag:
                kind = self.drag[0]
                if kind == "pier":
                    d = self.preview[0]
                    a = np.array([self.world(q) for q in d["samples"]])
                    _, i, t = self.near(ray, a[:-1], a[1:])
                    s = self.m.rw_lengths(d["samples"])
                    self.piers[self.pier] = (s[i]+t*(s[i+1]-s[i]))/s[-1]
                else:
                    q = self.controls[self.active]
                    if kind == "height":
                        x, y, z = self.world([q[0], q[1], 0.])
                        q[2] = round(min(60., max(0., self.rise_at(ray, x, z)-self.drag[1]-y)), 2)
                        self.say("▲ %.4g m" % q[2])
                    elif kind == "handle":
                        q[3:] = [p[0]-q[0], p[1]-q[1]]
                    else:
                        i = self.active
                        end = i in (0, len(self.controls)-1)
                        self.snap = self.find(p, ray, q[2] or None) if end else None
                        q[:3] = self.snap["point"] if self.snap else [p[0]-self.drag[1], p[1]-self.drag[2], q[2]]
                        if end:
                            self.ports[int(i > 0)] = self.link(self.snap, self.controls[1 if not i else -2])
                        self.say(("Joins a %s   " % self.snap["kind"] if self.snap else "") +
                                 "   ".join("%d m" % round(math.dist(q[:2], self.controls[j][:2])) for j in (i-1, i+1)
                                            if 0 <= j < len(self.controls)))
                    self.point(self.active)
            elif phase == "end":
                self.say("")
                self.snap = None
            if phase != "hover":
                self.refresh()

        def grab(self, p, mods, ray):
            """What a press in Edit takes: a height arrow, a point, a pier, a stretch of the road, or another road."""
            near = []
            for i, q in enumerate(self.controls):
                foot, top = self.world(q), self.arrow(q)
                near.append((self.off(ray, foot), "move", i, foot))
                mid = [(a+b)*.5 for a, b in zip(foot, top)]  # the upper half of the arrow
                near.append((self.near(ray, np.array([mid]), np.array([top]))[0], "height", i, top))
            for i, q in self.pier_marks():
                near.append((self.off(ray, q), "pier", i, q))
            near = [t for t in near if t[0] < self.tol(t[3])]
            if near:
                # Seen from above the arrow hides its point: the point wins.
                _, kind, i, at = min([t for t in near if t[1] != "height"] or near, key=lambda t: t[:2])
                self.pier = i if kind == "pier" else -1
                if kind == "pier":
                    if self.piers is None:
                        L = self.pier_length
                        self.piers = [d/L for d in self.pier_at]
                    return ("pier",)
                self.point(i)
                self.tabs.setCurrentIndex(2)
                q = self.controls[i]
                if kind == "height":
                    self.manual()
                    x, y, z = self.world(q)
                    return ("height", self.rise_at(ray, x, z)-y)
                if mods & ZQ.ShiftModifier:
                    return ("handle",)
                return ("move", p[0]-q[0] if not q[2] else 0., p[1]-q[1] if not q[2] else 0.)
            self.pier = -1
            if self.preview and self.controls:
                line = self.preview[0]["samples"]
                a = np.array([self.world(q) for q in line])
                d, i, t = self.near(ray, a[:-1], a[1:])
                if d < max(self.m.rw_width(self.preview[0]["options"])*.5, self.tol(a[i])):
                    s = self.m.rw_lengths(line)
                    knots = [s[min(range(len(line)), key=lambda j: math.dist(line[j][:2], c[:2]))] for c in self.controls]
                    at = s[i]+t*(s[i+1]-s[i])
                    j = min(max(0, bisect.bisect_right(knots, at)-1), len(self.sections)-1)
                    if mods & ZQ.ControlModifier:
                        self.insert((j+1, self.m.rw_station(line, at/s[-1])[0]))
                    else:
                        self.pick_section(j)
                        self.tabs.setCurrentIndex(1)
                    return None
            hit = self.under(ray)
            if hit:
                self.load(hit[0])
            else:
                self.reset()
            return None

        def load(self, k):
            """Take road `k` (drawn or of the plan) into the editor."""
            self.reset()
            row = self.rows.get(k, {})
            d = row.get("rw")
            self.editing = k if row else None
            draw = row.get("draw")
            if draw and self.m.rw_street_points(draw) != [list(p) for p in row["pts"]]:
                draw = None  # its points were changed elsewhere (the Blueprint map)
            self.replace = d["replace"] if d else row.get("replace", "") if row else k
            back, forward, pitch, *_ = self.lanes[k]
            if d or draw:
                o = (d or draw)["options"]
                family = RW_FAMILY.get(o["kind"], "Ramp")
            else:
                family = "Rail" if self.kinds[k] == "rail" else "Road"
                o = dict(lanes=max(1, back, forward), one_way=not (back and forward), lane=min(5., max(2.5, pitch)), smooth=0.)
                if family == "Rail":
                    o = dict(lanes=1, lane=4.4, smooth=0.)
                o["shoulder"] = min(8., max(0., (self.widths[k]-o["lane"]*(1 if family == "Rail" else back+forward))*.5))
            op, self.op = self.op, "Edit"
            self.kind(family)
            self.op = op
            self.keep = {a: b for a, b in o.items() if a not in self.fields} if d or draw else {}
            self.roadkind = o.get("kind", self.roadkind)
            for a, b in o.items():
                if a in self.fields:
                    self.set(a, b)
            self.set("profile", d["profile"] if d else "Manual")
            if d:
                self.group = d["group"]
                self.ports = [list(q) if q else None for q in d["links"]]
                self.controls = [list(q) for q in (self.ix["road_profiles"][k][2] or d["controls"])]
                self.piers = list(d["piers"]) if "piers" in d else None
            else:
                self.controls = [list(q) for q in (draw["controls"] if draw else self.m.rw_thin(self.roads[k], .3))]
                if not draw and not forward and family == "Road":
                    self.controls.reverse()
            self.legacy = bool(d) and "sections" not in d
            self.sections = [dict(q) for q in d["sections"]] if d and "sections" in d else [
                dict(style="Automatic", rise=0.) for _ in self.controls[1:]]
            self.point(0)
            self.pick_section(0)
            self.refresh()

        def _interchange(self, phase, p, mods, ray):
            if phase == "hover":
                if not self.center:
                    self.snap = self.find(p, ray, None)
                    self.hot = self.snap["point"] if self.snap else [*p, 0.]
                    self.say("On the crossing of two roads" if self.crossing() else "")
                    self.native()
                return
            if phase == "start":
                if self.center:
                    c = [*self.center, self.hub()]
                    for kind, q in (("height", self.arrow(c)), ("turn", self.world(self.turn_point())), ("move", self.world(c))):
                        if self.off(ray, q) < self.tol(q) and (kind != "height" or self.off(ray, self.world(c)) > self.tol(q)):
                            self.drag = (kind, self.rise_at(ray, c[0], c[1])-self.val("lift") if kind == "height" else 0.)
                            return
                hit = self.under(ray)
                group = hit and self.rows.get(hit[0], {}).get("rw", {}).get("group")
                self.snap = self.find(p, ray, None)
                if group:
                    self.take(group)
                    return
                self.reset()
                self.snap = self.find(p, ray, None)
                self.hosts = self.crossing()
                self.center = list(self.snap["point"][:2]) if self.hosts else list(p)
                self.set("cx", self.center[0])
                self.set("cz", self.center[1])
                self.drag = ("move", 0.)
            elif phase == "drag" and self.drag and not self.hosts:
                kind, h = self.drag
                if kind == "turn":
                    self.set("yaw", round(math.degrees(math.atan2(p[1]-self.center[1], p[0]-self.center[0]))/5)*5.
                             if mods & ZQ.ShiftModifier else math.degrees(math.atan2(p[1]-self.center[1], p[0]-self.center[0])))
                    self.say("%.0f°" % self.val("yaw"))
                elif kind == "height":
                    self.set("lift", round(self.rise_at(ray, *self.center)-h, 2))
                    self.say("▲ %.4g m" % self.val("lift"))
                else:
                    self.center = list(p)
                    self.set("cx", p[0])
                    self.set("cz", p[1])
            elif phase == "end":
                self.say("")
            self.refresh()

        def crossing(self):
            """The two roads of the crossing under the mouse, as attachments, or None."""
            if not self.snap or self.snap["kind"] != "crossing":
                return None
            got = {}
            for k, f in self.snap["roads"]:
                if 0. < f < 1. and self.kinds.get(k) != "rail":
                    got.setdefault(k, f)
            return [self.m.rw_link(k, f, 1) for k, f in list(got.items())[:2]] if len(got) > 1 else None

        def take(self, group):
            """Take a whole interchange that is there: it moves, turns and rises as one."""
            self.reset()
            names = [k for k, r in self.rows.items() if (r.get("rw") or {}).get("group") == group and group]
            inside = set(names)
            if any(q and q[0] not in inside for k in names for q in self.rows[k]["rw"]["links"]):
                self.stats.setText("This interchange is attached to the streets it was placed on: use Edit on its ramps.")
                return
            self.members = names
            self.presets(False)
            spines = [self.roads[k] for k in names if self.rows[k]["rw"]["options"]["kind"] in ("Highway", "Expressway")]
            at = [self.m.rw_station(r, .5)[0] for r in spines] or [[float(v) for v in np.mean(self.roads[names[0]], 0)]]
            self.center = self.origin = [sum(p[i] for p in at)/len(at) for i in (0, 1)]
            self.center = list(self.center)
            self.set("cx", self.center[0])
            self.set("cz", self.center[1])
            self.refresh()

        # ----- the draft
        def shaped(self, c):
            """The controls with the tangents an end needs to leave or join a road smoothly."""
            c = [list(p) for p in c]
            if len(c) < 2:
                return c
            for j, port in enumerate(self.ports):
                if not port or port[0] not in self.roads or len(c[-j]) == 5:
                    continue
                _, u, _ = self.m.rw_station(self.roads[port[0]], port[1])
                other = c[1 if not j else -2]
                L = math.dist(c[-j][:2], other[:2])
                if self.type == "Ramp":
                    run = min(L*.45, max(3., self.val("merge")*.6))
                    c[-j] += [d*port[2]*run for d in u]
                elif port[1] in (0., 1.):  # carry on in the direction of the road it extends
                    out = [d*(1 if port[1] else -1)*(-1 if j else 1) for d in u]
                    v = self.m.rw_unit(*(((other[i]-c[-j][i])*(-1 if j else 1)) for i in (0, 1)))
                    if out[0]*v[0]+out[1]*v[1] > .3:
                        run = min(L*.4, self.val("radius"))
                        c[-j] += [d*run for d in out]
            return c

        def build(self, hover=None):
            m, o = self.m, self.options()
            if self.op == "Interchange":
                if self.members:
                    out = []
                    for k in self.members:
                        out.append(dict(m.rw_move(self.rows[k]["rw"], self.origin, self.val("yaw"), self.center, self.val("lift")), update=k))
                    return out
                if self.hosts:
                    return m.rw_on_hosts(self.roads, self.rows, self.hosts, dict(o, kind="Highway"))
                if not self.center:
                    return []
                made = m.rw_junction(*self.center, dict(o, kind="Highway", one_way=False, lanes=max(2, o["lanes"]), barrier=True))
                return [m.rw_move(d, self.center, 0., self.center, self.val("lift")) for d in made] if self.val("lift") else made
            c, sections, ports = self.controls, self.sections, self.ports
            if hover and c and math.dist(c[-1][:2], hover[:2]) > .5:
                c = c+[hover]
                sections = sections+[dict(style=self.val("style"), rise=self.val("rise"))]
                ports = [ports[0] or self.link(self.ends[0], hover), self.link(self.snap, c[-2])]
            if len(c) < 2:
                return []
            keep, self.ports = self.ports, ports
            try:
                if self.type == "Ramp" and self.op == "Draw" and len(c) == 2 and all(ports) and ports[0][0] != ports[1][0]:
                    d = m.rw_connector(self.roads, *ports, o)
                    sections = [dict(sections[0]) for _ in d["controls"][1:]]
                    return [m.rw_design(d["controls"], o, "Manual", ports, "", "", sections)]
                old = self.op == "Edit" and self.legacy and all(q["style"] == "Automatic" and not q["rise"] for q in sections)
                return [m.rw_design(self.shaped(c) if self.op == "Draw" else c, o, self.val("profile"), ports, self.group, self.replace,
                                    None if old else sections, self.piers)]
            finally:
                self.ports = keep
        legacy = False

        def nearby(self, lo, hi, pad=0.):
            b = self.box
            return [self.names[i] for i in np.where((b[:, 0]-pad <= hi[0]) & (b[:, 1]-pad <= hi[1]) & (b[:, 2]+pad >= lo[0]) &
                                                    (b[:, 3]+pad >= lo[1]))[0]] if len(b) else []

        def refresh(self, hover=None):
            if self.busy or self.ix is None:
                return
            m = self.m
            self.preview, self.marks = [], []
            self.remove.setEnabled(bool(self.editing or self.members))
            self.apply.setEnabled(False)
            self.where.setText("Bridge of stretch %d of %d" % (self.section+1, len(self.sections)) if 0 <= self.section < len(self.sections)
                               and self.op == "Edit" else "Bridge of the next stretch")
            text = "" if self.stats.text().startswith("This interchange") and not self.center else None
            if text is None:
                self.stats.setText("")
            try:
                self.preview = self.build(hover)
                if self.preview:
                    hosts, widths = dict(self.roads), dict(self.widths)
                    for i, d in enumerate(self.preview):
                        if d["options"]["kind"] in m.RW_TYPES[3:8]:
                            d["samples"] = m.rw_taper(d["samples"], d["links"], hosts, widths, d["options"]["merge"])
                        hosts[d.get("update") or "@"+str(i)] = d["samples"]
                        widths[d.get("update") or "@"+str(i)] = m.rw_width(d["options"])
                    xy = np.array([p[:2] for d in self.preview for p in d["samples"]])
                    lo, hi = xy.min(0), xy.max(0)
                    mine = {self.editing, self.replace, *self.members}
                    existing = [(k, self.roads[k], self.rows.get(k, {}).get("rw", {}).get("options", {}).get("thickness", .5))
                                for k in self.nearby(lo, hi) if k not in mine]
                    test = m.rw_checks(self.preview, existing, self.ix)
                    self.marks = test["marks"]
                    L = sum(m.rw_lengths(d["samples"])[-1] for d in self.preview)
                    top = max(p[2] for d in self.preview for p in d["samples"])
                    self.stats.setText("%s   %d m long · %.1f m wide\nGrade %.1f %% · top %.4g m · clearance %s\n%s" % (
                        self.editing or self.replace or self.type, round(L), m.rw_width(self.preview[0]["options"]), test["grade"], top,
                        "—" if test["clearance"] is None else "%.1f m" % test["clearance"], " · ".join(test["warnings"])))
                    self.apply.setEnabled(hover is None or len(self.controls) > 1)
            except (ValueError, KeyError) as error:
                self.stats.setText(str(error))
            self.native()

        # ----- the preview in the view
        def frames(self):
            """Each design of the draft as the generator will see it: (road, frame)."""
            out = []
            xy = np.array([p[:2] for d in self.preview for p in d["samples"]])
            mine = {self.editing, self.replace, *self.members}
            others = [dict(pts=self.ix["road_profiles"][k][1], width=self.widths[k])
                      for k in self.nearby(xy.min(0), xy.max(0), 20.) if k not in mine]
            for d in self.preview:
                ys = [p[2] for p in d["samples"]]
                f = dict(id="draft", rw=d, width=self.m.rw_width(d["options"]), pts=[self.world(p) for p in d["samples"]],
                         profile_y=ys, elevated=max(ys) > .5)
                frame = self.m.rw_frame(f, others, self.ground)
                if frame:
                    out.append((f, frame))
            return out

        def pier_marks(self):
            """[(index, point)] of the piers of the road being edited."""
            if self.op != "Edit" or len(self.preview) != 1:
                return []
            got = self.frames()
            if not got:
                return []
            _, frame = got[0]
            self.pier_length, self.pier_at = frame["length"], [d for d, _ in frame["piers"]]
            t = self.preview[0]["options"]["thickness"]
            marks = [(i, frame["at"](d, 0., -t-1.5)) for i, d in enumerate(self.pier_at)]
            if self.piers is None:
                return marks
            at = [min(range(len(self.piers)), key=lambda j: abs(self.piers[j]*frame["length"]-d)) for d in self.pier_at]
            return [(j, q) for j, (_, q) in zip(at, marks)]

        def solid(self):
            """The draft as real geometry: decks, piers, structures, rails. Several roads at once: their decks and piers only."""
            geo = hou.Geometry()
            if not self.preview:
                return geo
            V, Q, C, n = [], [], [], 0
            many = len(self.preview) > 2
            for f, frame in self.frames():
                strips, members = self.m.rw_parts(f, frame, True)
                for _, v, ids, mat, _ in strips:
                    v = np.asarray(v, np.float32)
                    V.append(v)
                    Q.append(np.asarray(ids).reshape(-1, 4)+n)
                    C.append(np.tile(np.float32(RW_COLORS[mat]), (len(v), 1)))
                    n += len(v)
                items = [(mat, it) for (name, mat, _), its in members.items() if not many or name in ("Piers", "Caps") for it in its]
                if not items:
                    continue
                pos = np.array([it[2] for _, it in items])
                yaw, roll = np.array([it[3] for _, it in items]), np.array([it[5][1] for _, it in items])
                size = np.array([it[4] for _, it in items])
                unit = np.array([(x, y, z) for y in (0., 1.) for z in (-.5, .5) for x in (-.5, .5)])
                b = unit[None]*size[:, None]
                x = b[..., 0]*np.cos(roll)[:, None]-b[..., 1]*np.sin(roll)[:, None]
                y = b[..., 0]*np.sin(roll)[:, None]+b[..., 1]*np.cos(roll)[:, None]
                z = b[..., 2]
                c, s = np.cos(yaw)[:, None], np.sin(yaw)[:, None]
                v = (np.stack((x*c+z*s, y, z*c-x*s), 2)+pos[:, None]).reshape(-1, 3).astype(np.float32)
                V.append(v)
                Q.append((RW_BOX[None]+8*np.arange(len(items))[:, None, None]).reshape(-1, 4)+n)
                shade = np.tile(np.float32([.72, .72, .72, .72, 1., 1., 1., 1.]), len(items))[:, None]
                C.append(np.repeat(np.float32([RW_COLORS[mat] for mat, _ in items]), 8, 0)*shade)
                n += len(v)
            geo.createPoints(((0., 0., 0.),)*n)
            geo.setPointFloatAttribValuesFromString("P", np.concatenate(V).tobytes())
            geo.addAttrib(hou.attribType.Point, "Cd", (1., 1., 1.))
            geo.setPointFloatAttribValuesFromString("Cd", np.concatenate(C).tobytes())
            geo.createPolygons(np.concatenate(Q).tolist())
            return geo

        def native(self):
            state = self.state
            if not hasattr(state, "snapmark"):
                return
            if self.faces is None:
                self.faces = hou.GeometryDrawable(state.scene_viewer, hou.drawableGeometryType.Face, "metropolaris_road_solid")
                self.faces.setParams({"color1": hou.Vector4((1., 1., 1., 1.)), "fade_factor": .25})
            for d in (self.faces, state.ghost, state.snapmark, state.loose):
                d.show(False)
            if not self.shown or self.ix is None:
                state._redraw()
                return
            if self.preview:
                self.faces.setGeometry(self.solid())
                self.faces.show(True)
            up = lambda p, y=.4: (p[0], p[1]+y, p[2])
            lines, dots = [], []
            for d in self.preview:
                w = self.m.rw_width(d["options"])
                lines += [[up(self.world(p)) for p in side] for side in self.m.rw_envelope(d["samples"], w)]
            handles = [[*self.center, self.hub()]] if self.op == "Interchange" and self.center else self.controls
            for i, p in enumerate(handles):
                x, y, z = self.world(p)
                dots.append((x, y+.4, z))
                if p[2]:
                    lines.append([(x, y-p[2], z), (x, y, z)])
                if self.op != "Draw":
                    tip = self.arrow(p)
                    k = (tip[1]-y)*.12
                    lines += [[(x, y, z), tip], [(x-k, tip[1]-2*k, z), tip, (x+k, tip[1]-2*k, z)], [(x, tip[1]-2*k, z-k), tip, (x, tip[1]-2*k, z+k)]]
                if len(p) == 5 and self.op == "Edit":
                    lines.append([(x, y+.4, z), (x+p[3], y+.4, z+p[4])])
            if self.op == "Interchange" and self.center and not self.hosts:
                q = up(self.world(self.turn_point()))
                dots.append(q)
                lines.append([up(self.world(handles[0])), q])
            if self.op == "Edit":
                dots += [q for _, q in self.pier_marks()]
                if 0 <= self.section < len(self.sections) and self.preview:
                    line = self.preview[0]["samples"]
                    i, j = (min(range(len(line)), key=lambda n: math.dist(line[n][:2], self.controls[k][:2])) for k in (self.section, self.section+1))
                    lines.append([up(self.world(p), 1.2) for p in line[i:j+1]])
            hot = self.snap["point"] if self.snap else self.hot if self.op != "Edit" and self.hot else None
            if hot:
                dots.append(up(self.world(hot)))
            geo = hou.Geometry()
            for line in lines:
                poly = geo.createPolygon(is_closed=False)
                for q in geo.createPoints(line):
                    poly.addVertex(q)
            state.ghost.setParams({"color1": hou.Vector4((1., .62, .12, 1.)), "line_width": 2.})
            state.ghost.setGeometry(geo)
            state.ghost.show(bool(lines))
            color = {"road end": GREEN, "crossing": YELLOW, "road": BLUE}.get(self.snap and self.snap["kind"], (1., .81, .37, 1.))
            state.snapmark.setParams({"color1": hou.Vector4(color), "radius": 7.})
            state.snapmark.setGeometry(points_geo(dots))
            state.snapmark.show(bool(dots))
            red = [up(self.world(p)) for p in self.marks]
            if self.op == "Draw" and not self.controls:
                red += [up(self.world([x, z, 0.])) for x, z in self.open]
            state.loose.setGeometry(points_geo(red))
            state.loose.show(bool(red))
            state._redraw()
        open = ()

        # ----- write
        def commit(self):
            self.refresh()
            if not self.preview:
                return
            a = self.state._authored()
            try:
                self.m.rw_apply(a, self.preview, self.editing)
                self.m.authored_load(self.m.authored_dump(a))
                self.state._write(a, "Roads")
            except (ValueError, StopIteration) as err:
                self.stats.setText("Not built: "+str(err))
                return
            self.reset()
            self.sync(self.state._index())
            self.state._redraw()

        def delete(self):
            names = self.members or [self.editing] if self.members or self.editing else []
            if names:
                a = self.state._authored()
                for k in names:
                    self.m.authored_remove_road(a, k)
                self.state._write(a, "Remove Road")
                self.reset()
                self.sync(self.state._index())
