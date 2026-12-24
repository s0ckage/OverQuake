# SPDX-License-Identifier: GPL-2.0-or-later
"""Check material continuity and the named Vulkan profile without game data."""
import math
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "overquake/weapons"))
from prepare_local_hq import lathe_normal, rocket_fin_normal


class Cinema(unittest.TestCase):
    def test_projected_skylight(self):
        shader=(ROOT/"code/renderervk/shaders/scene_effects.frag").read_text()
        self.assertIn("camera.reflectionView.x*texel.x",shader)
        self.assertIn(".067*rays*weight",shader)
        self.assertNotIn(".32*sunDirection.x,-.58",shader)

    def test_competitive_lightmaps(self):
        profiles = (ROOT / "code/qcommon/graphics_profiles.def").read_text()
        self.assertIn('"r_picmip", GFX_ALL, "16", "0", "2"',profiles)
        self.assertIn('"r_oqSoftLightmaps", GFX_VK, "-1"',profiles)
        bsp = (ROOT / "code/renderervk/tr_bsp.c").read_text()
        self.assertIn("if(!tr.localMaterials && r_picmip->integer<6)return;",bsp)
        gate = bsp.index("if(!tr.localMaterials)return;")
        self.assertLess(bsp.index("LM_ClaimChart("),gate)
        self.assertLess(gate,bsp.index("if(natural>0 || mix>0)"))
        self.assertIn("!(p[0]|p[1]|p[2])",bsp)

    def test_stock_vent_backing(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import prepare_local_hq as gen
        blob = gen.VERTEX.pack(1461,-24,321,0)
        model = SimpleNamespace(header=[0]*11,surfaces=[([0]*11+[len(blob)],blob,[])])
        with patch.object(gen,"load_model",return_value=model), \
                patch.object(gen,"repack_surface",side_effect=StopIteration) as rep:
            model.header[4] = 2
            self.assertEqual(gen.rocket_vent_liner(blob),blob)
            rep.assert_not_called()
            model.header[4] = 1
            self.assertRaises(StopIteration,gen.rocket_vent_liner,blob)
            points = rep.call_args.args[2][1:]
            self.assertEqual(len(points),22)
            uv = rep.call_args.args[3]
            self.assertEqual(uv[:2],uv[-2:])
            self.assertAlmostEqual(uv[10][1]*256,1.)
            self.assertTrue(150 < uv[10][0]*256 < 152)
            self.assertTrue(187 < uv[11][0]*256 < 189)
            self.assertEqual(len(rep.call_args.args[4]),20)
            self.assertEqual({p[0] for p in points},{1452,1676})
            self.assertLess(points[0][1],-150)
            self.assertGreater(points[-1][1],125)

    def test_tube_chart_join(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        import prepare_local_hq as gen
        for sign in (-1,1):
            points = [(535, sign*177-19, 46, gen.encode_normal((0,sign*.99,-.10))),
                      (535, sign*177-19, 46, gen.encode_normal((0,sign*.89,-.45))),
                      (535, sign*177-19, 46, gen.encode_normal((1,0,0)))]
            blob = b"".join(gen.VERTEX.pack(*v) for v in points)
            model = SimpleNamespace(header=[0]*11,surfaces=[([0]*11+[len(blob)],blob,[])])
            with patch.object(gen,"load_model",return_value=model):
                out = list(gen.VERTEX.iter_unpack(gen.rocket_lower_tube(blob)))
            self.assertEqual(out[0],out[1])
            self.assertEqual(out[2],points[2])
            self.assertEqual([v[:3] for v in out],[v[:3] for v in points])

    def test_grating_and_filter_limits(self):
        scene = (ROOT / "code/renderervk/shaders/scene_effects.frag").read_text()
        count = int(re.search(r"float stepY=span/(\d+)\.", scene)[1])
        self.assertIn(f"for(int j=0;j<{count};j++)", scene)
        self.assertIn("smoothstep(vec2(.008),vec2(.036),stepZ)", scene)
        self.assertIn("filterScattering(occlusion,distance)", scene)
        # Multiple bars inside the aperture with both edges and centre clear.
        self.assertIn("float phase=(lane+.25+",scene)
        self.assertIn("smoothstep(0.,.038,sunCoverage.z)",scene)
        for phase in (.125, .375, .625, .875):
            blocked = 0
            for j in range(count):
                u = 2*((j*.61803399+.5+.36*(phase-.5)) % 1)-1
                side = u/(1+math.sqrt(max(0,1-abs(u))))
                blocked += .12 < abs(side) < .31 or .54 < abs(side) < .69
            self.assertGreater(blocked/count, .25)
            self.assertLess(blocked/count, .55)
        for dx, dy in ((0.,0.),(.5,1.),(1.,1.)):
            weights = (1-.25*(dx+dy), .25*dx, .25*dy)
            self.assertAlmostEqual(sum(weights), 1.)
            self.assertGreaterEqual(min(weights), 0.)
            if dx == dy == 0.: self.assertEqual(weights[0], 1.)

    def test_fractional_focus(self):
        scene = (ROOT / "code/renderervk/shaders/scene_effects.frag").read_text()
        self.assertIn("segment * coverage * aperture", scene)
        def kernel(count):
            return [min(1., max(0., count-i)) for i in range(32)]
        for n in range(6,33):
            a,b = kernel(n-1e-6),kernel(n+1e-6)
            self.assertLess(sum(abs(x-y) for x,y in zip(a,b)), 3e-6)
            self.assertEqual(sum(kernel(n)), n)

    def test_subpixel_aperture(self):
        shaders = ROOT / "code/renderervk/shaders"
        scene = (shaders / "scene_effects.frag").read_text()
        vert = (shaders / "scene_effects.vert").read_text()
        self.assertIn("coverage) * viewFade", vert)
        self.assertIn("textureGather(sceneDepth, clamp(uv", scene)
        self.assertIn("mix(sky.w,sky.z,f.x),mix(sky.x,sky.y,f.x)", scene)
        self.assertIn("skyEdge * smoothstep(80.,256.,distance)", scene)
        self.assertNotIn("if(edge==center)", scene)
        self.assertIn("filterScattering(scattering,distance)", scene)
        self.assertIn("visible=vec4(equal(depths", scene)
        # Vulkan gather order is lower-left, lower-right, upper-right, upper-left.
        # Only clear depth admits light. Even one ULP from clear is opaque.
        for far in (0., 1.):
            other = math.nextafter(far, 1. - far)
            for mask in range(16):
                depths = [far if mask & (1 << i) else other for i in range(4)]
                a, b, c, d = [float(v == far) for v in depths]
                for i in range(17):
                    x, y = i/16, .25
                    value = ((1-x)*d+x*c)*(1-y)+((1-x)*a+x*b)*y
                    self.assertTrue(0. <= value <= 1.)
                    if mask == 0: self.assertEqual(value, 0.)
                    if mask == 15: self.assertEqual(value, 1.)
                    if mask == 6: self.assertEqual(value, x)
                    if mask == 9: self.assertEqual(value, 1.-x)

    def test_sun_cutoff_and_angular_coverage(self):
        scene = (ROOT / "code/renderervk/shaders/scene_effects.frag").read_text()
        self.assertIn("log(tailScale/.0015)/extinction", scene)
        self.assertIn("1.-tail*smoothstep(.0015,.0045,tailScale*tail)", scene)
        self.assertIn("float((i*13)&31)", scene)
        self.assertEqual(sorted((13*i)&31 for i in range(32)), list(range(32)))
        for peak in (.00191, .005, .012, .05, .13, .24):
            scale = max(.012, peak)
            cutoff = math.log(scale/.0015)

            def beam(integral):
                residual = math.exp(-integral)
                t = min(1., max(0., (scale*residual-.0015)/.003))
                return peak*(1.-residual*t*t*(3.-2.*t))

            self.assertEqual(beam(0.), 0.)
            # Crossing the early exit, even by a whole sample interval,
            # no longer causes a jump in intensity.
            self.assertAlmostEqual(beam(cutoff-1.e-5), beam(cutoff+1.), places=10)
            curve = [beam(cutoff*i/100) for i in range(101)]
            self.assertEqual(curve, sorted(curve))
            self.assertAlmostEqual(curve[-1], peak)

    def test_material_chart_limits(self):
        shader = (ROOT / "code/renderervk/shaders/gen_frag.tmpl").read_text()
        self.assertIn("abs(dx.x*dy.y - dx.y*dy.x)", shader)
        self.assertGreaterEqual(shader.count("chartQuality("), 3)
        self.assertIn("shadow*conductor*(1.-lobe)", shader)
        self.assertIn("smoothstep(.23,.37,metal)", shader)
        # A line may have two nonzero derivatives. Its tangent is still singular.
        def quality(u, v):
            area = abs(u[0]*v[1] - u[1]*v[0])
            ratio = area/max(sum(t*t for t in u+v), 1.e-20)
            t = min(1., max(0., (ratio-.0001)/.0009))
            return t*t*(3.-2.*t)
        for scale in (.00001, 1., 1024.):
            self.assertEqual(quality((scale, scale), (2*scale, 2*scale)), 0.)
            for sign in (-1., 1.):
                self.assertEqual(quality((scale, 0.), (0., sign*scale)), 1.)
            self.assertTrue(0. < quality((scale, 0.), (0., scale*.0005)) < 1.)

    def test_rocket_floor_keeps_position_and_samples_steel(self):
        from prepare_local_hq import rocket_crown, repack_surface, UV, VERTEX
        points = [(1461,103,154,0),(1528,146,155,0),(1528,102,154,0)]
        head = [b"IDP3",b"shell",0,1,0,3,1,108,120,120,144,168]
        header, buf, faces = rocket_crown(repack_surface(head,b"",points,[(0.,0.)]*3,[(0,1,2)]))
        vertices = list(VERTEX.iter_unpack(buf[header[10]:header[11]]))
        uv = list(UV.iter_unpack(buf[header[9]:header[10]]))
        self.assertEqual([vertices[i] for i in faces[0]], points)
        self.assertEqual(len(set(uv[i] for i in faces[0])), 3)
        for i in faces[0]:
            self.assertTrue(0 < uv[i][0] < .19 and .2 < uv[i][1] < .4)

    def test_profile(self):
        source = (ROOT / "code/qcommon/graphics_profiles.def").read_text()
        rows = {}
        for line in source.splitlines():
            if "GFX_VK" in line or "GFX_ALL" in line:
                fields = re.findall(r'"([^"]*)"', line)
                if len(fields) in (6, 7, 8):
                    rows[fields[0]] = fields[1:7]
        self.assertEqual(rows["r_mapGreyScale"], [""] * 5)
        self.assertEqual(rows["r_ext_multisample"][-1], "0")
        for key in ("r_vkSSAO","r_vkSunRays","r_flares","r_vkDepthOfField","r_vkScreenSpaceReflections"):
            self.assertEqual(rows[key][0], "0")
            self.assertEqual(rows[key][-1], "1")
        for key, value in {
            "r_depthOfFieldStrength": "45",
            "r_motionBlurStrength": "16",
            "r_dofFocusDistance": "540",
            "r_dofTransitionDistance": "760",
            "r_vkScreenSpaceReflections": "1",
            "r_screenSpaceReflectionStrength": "94",
            "r_colorGrade": "4",
            "r_oqFXAA": "1",
            "r_flareStrength": "60",
            "r_vkSSAO": "1",
            "r_ssaoStrength": "70",
            "r_cinemaStrength": "100",
            "r_sunRayStrength": "66",
            "r_oqWeaponLight": "0.68",
            "r_adaptiveSharpening": "1",
            "r_lodbias": "-2",
            "r_bloom": "0",
            "r_enableBloom": "1",
            "r_oqMaterials": "1",
        }.items():
            with self.subTest(setting=key):
                self.assertEqual(rows[key][-1], value)

    def test_rocket_fin_normals(self):
        for side, points in ((1, [(1498,160,91), (1561,252,95), (1720,275,95)]),
                             (-1, [(1496,-203,86), (1559,-295,87), (1717,-320,87)])):
            for p in points:
                with self.subTest(point=p):
                    top = rocket_fin_normal(p, (-.45, side*.30, .84))
                    bottom = rocket_fin_normal(p, (-.26, side*.55, -.79))
                    self.assertIsNotNone(top)
                    self.assertEqual(top, bottom)
                    self.assertAlmostEqual(math.hypot(*top), 1)
                    self.assertIsNone(rocket_fin_normal(p, (.94, side*.34, .05)))
                    self.assertIsNone(rocket_fin_normal(p, (0, -side, 0)))
        self.assertIsNone(rocket_fin_normal((1600,146,154), (0,.93,.36)))

    def test_sky_survives_dynamic_light_passes(self):
        backend = (ROOT / "code/renderervk/tr_backend.c").read_text()
        resets = re.findall(r'backEnd\.skyRenderedThisView\s*=\s*qfalse', backend)
        self.assertEqual(len(resets), 1)
        begin = backend.split("void RB_BeginDrawingView(", 1)[1].split("\n}", 1)[0]
        self.assertIn(resets[0], begin)

    def test_lamp_interface(self):
        vk = ROOT / "code/renderervk"
        defs = (vk / "shaders/scene_effects_params.glsl").read_text()
        count = int(re.search(r'SCENE_LAMPS\s*=\s*(\d+)', defs)[1])
        self.assertGreaterEqual(count, 12)  # Two rows on Overkill.
        self.assertLessEqual(count + 2, 16)  # Also UV and solar coverage.
        self.assertRegex((vk / "vk_lamps.h").read_text(), rf'#define VK_SCENE_LAMPS {count}\b')
        for stage in ("vert", "frag"):
            code = (vk / f"shaders/scene_effects.{stage}").read_text()
            self.assertIn("uvec4 screenLights[SCENE_LAMPS]", code)
            self.assertRegex(code, rf'location\s*=\s*{count+1}\).*vec3 sunCoverage;')

    def test_shotgun_laser_hidden_before_skin_override(self):
        shared = (ROOT / "code/renderercommon/skin_lookup.h").read_text()
        self.assertIn('"w_shotgun02"', shared)
        self.assertIn('"/shotgun/shotgun"', shared)
        for renderer in ('renderergl1', 'renderergl2', 'renderervk'):
            code = (ROOT / "code" / renderer / "tr_mesh.c").read_text()
            mesh = code.split("void R_AddMD3Surfaces(", 1)[1]
            self.assertLess(mesh.index("R_SkipMeshSurface("), mesh.index("ent->e.customShader"))

    def test_sky_batches(self):
        shader = (ROOT / "code/renderervk/shaders/scene_effects.vert").read_text()
        size = int(re.search(r"const int batch = (\d+);", shader)[1])
        counts = [int(n) for n in re.findall(r"skyCoverage\(.*?farDepth,\s*(\d+)\)", shader)]
        self.assertEqual(sorted(counts), [96, 384, 1152])
        self.assertIn("skyTap(anchor, radius, farDepth, samples, k + i)", shader)
        self.assertIn("sum += taps[i]", shader)
        self.assertIn("inside ? 1.0 - smoothstep(.15, 1.0, r2) : 0.0", shader)
        for count in counts:
            order = [k + i for k in range(0, count, size) for i in range(size)]
            self.assertEqual(order, list(range(count)))

    def test_hdr_shoulder_and_depth_reuse(self):
        shaders = ROOT / "code/renderervk/shaders"
        output = (shaders / "gamma.frag").read_text()
        scene = (shaders / "scene_effects.frag").read_text()
        self.assertIn("adjacent = vec4(left, top, right, bottom)", scene)
        self.assertIn("float positive = adjacent[i + 2]", scene)
        self.assertIn("float negative = adjacent[i]", scene)
        self.assertIn("if (scatter > 0.)", scene)
        self.assertIn("float peak = max(scene.r, max(scene.g, scene.b));", output)
        knee = float(re.search(r"excess = max\(peak - (\.\d+)", output)[1])
        shoulder = float(re.search(r"excess / \(1\. \+ excess / (\.\d+)", output)[1])
        self.assertAlmostEqual(knee + shoulder, 1.)
        last = -1.
        for i in range(2049):
            peak = i / 128.
            gain = (knee + max(0., peak-knee)/(1.+max(0., peak-knee)/shoulder))/max(knee, peak)
            r, g, b = [v * gain for v in (.12*peak, .86*peak, peak)]
            self.assertTrue(last < b < 1.)
            if peak <= knee:
                self.assertEqual(peak, b)
            self.assertAlmostEqual(r, .12*b)
            self.assertAlmostEqual(g, .86*b)
            last = b

    def test_view_weapon_steel(self):
        shader = (ROOT / "code/renderervk/shaders/gen_frag.tmpl").read_text()
        functions = shader[shader.index("float weaponSteel("):]
        self.assertIn("mix(alloy, 1., bare)", functions)
        self.assertIn("dot(delta, delta)", functions)
        lobe = functions.split("float steelRecovery")[0]
        self.assertNotRegex(lobe, r"\btexture\w*\(")
        self.assertIn("vec3 delta = ray - key;", lobe)
        self.assertNotIn("ray.yz", lobe)
        # The dominant light, not a fixed model-space strip, sets the axis.
        for rough in (.44, .56, .65):
            width = .24 + .55 * rough
            def response(angle):
                d = 2. - 2. * math.cos(angle)
                band = width**2 / (width**2 + d)
                return band * (.52 + .48 * band)
            values = [response(i * math.pi/64) for i in range(65)]
            self.assertEqual(values[0], 1.)
            self.assertTrue(all(a > b > 0. for a, b in zip(values, values[1:])))
        recovery = functions.split("float steelRecovery")[1].split("}")[0]
        self.assertLess(recovery.index("if (steel <= 0.)"), recovery.index("textureLod"))
        self.assertIn("dot(chromaShift,chromaShift)", recovery)
        self.assertIn("clamp(.56*delta/max(.12,y),0.,.26)", recovery)

        # Derive the ramp endpoints from the shader. Test actual finish
        # ranges shared by the stock QL weapon atlases without game data.
        def ramp(argument, x, index=0):
            pairs = re.findall(r"smoothstep\(([.\d]+), ([.\d]+), " + argument + r"\)",
                               functions.split("float brushedLobe")[0])
            low, high = map(float, pairs[index])
            self.assertGreater(high, low)
            t = min(1., max(0., (x-low)/(high-low)))
            return t*t*(3.-2.*t)

        def steel(metal, smoothness, peak, chroma):
            metal_confidence = ramp("metal", metal)
            signal = ((1.-metal_confidence)*ramp("peak", peak)
                      + metal_confidence*ramp("peak", peak, 1))
            bare = (1.-ramp("chroma", chroma))*signal
            alloy = .43*ramp("metal", metal, 1) + .57*ramp("metal", metal, 2)
            return ramp("metal", metal, 3)*ramp("smoothness", smoothness)*(alloy*(1.-bare)+bare)

        # Baked shade on an otherwise uniform conductor must not change
        # which specular lobe is selected. Preserve paint and black grips.
        for peak in (.15, .19, .31, .53):
            self.assertAlmostEqual(steel(.38, .45, peak, .03), 1.)
        self.assertEqual(steel(.19, .45, .08, .01), 0.)
        self.assertEqual(steel(.38, .45, .18, .15), steel(.38, .45, .60, .15))

        self.assertEqual(steel(0., .50, .55, 0.), 0.)    # grip
        self.assertEqual(steel(.19, .48, .60, .40), 0.)  # paint
        self.assertGreater(steel(.67, .46, .18, 0.), .95)  # vent floor
        self.assertGreater(steel(.44, .38, .62, .30), .30)  # oxidised blade
        self.assertGreater(steel(.46, .36, .46, .04), .95)  # shotgun
        self.assertIn("if (lightPos.w > .5)\n            steel = weaponSteel(", shader)
        self.assertIn("clamp(lightColor.y, 0., 1.)", shader)
        self.assertIn("steel * orm.r * headroom", shader)
        # Headroom follows the same interpolation as the reflected lobe.
        self.assertIn("peak + mix(shine,sheen,conductor)", shader)
        self.assertIn("shine=mix(shine,sheen/(1.+.66*sheen),conductor)", shader)
        self.assertNotIn("peak + shine + sheen", shader)
        self.assertIn("lightColor.z>.5 ? color0.rgb : color1.rgb", shader)
        world = shader.split("vec3 worldSurface(")[1].split("#elif")[0]
        self.assertIn("dot(baked,", world)
        self.assertNotIn("vec3(.38,-.42,.82)", world)
        self.assertIn("brushedLobe(reflection, key, rough)", shader)

    def test_partial_sun_occlusion(self):
        source = (ROOT / "code/renderervk/shaders/scene_effects.vert").read_text()
        rays = re.search(r"coverage\.x = skyCoverage\(anchor, aspect \* ([.\d]+), farDepth, (\d+)\)", source)
        disc = re.search(r"vec2 disc = aspect \* ([.\d]+);", source)
        flare = re.search(r"coverage\.y = skyCoverage\(anchor, disc, farDepth, (\d+)\)", source)

        def visibility(radius, samples, half_width):
            visible = total = 0
            for k in range(samples):
                r2 = (k + .5) / samples
                x = radius * math.cos(k * 2.39996323) * math.sqrt(r2)
                t = max(0., (r2 - .15) / .85)
                weight = 1 - t * t * (3 - 2 * t)
                total += weight
                if abs(x) > half_width:
                    visible += weight
            return visible / total

        # Central beam occludes the disc but leaves sky on both sides.
        radius, count = float(rays[1]), int(rays[2])
        self.assertEqual(visibility(float(disc[1]), int(flare[1]), .025), 0)
        self.assertGreater(visibility(radius, count, .025), .45)
        self.assertLess(visibility(radius, count, .025), .9)
        self.assertEqual(visibility(radius, count, .15), 0)

    def test_barrel_seams(self):
        for x in (225, 450, 1224):
            self.assertEqual(lathe_normal("shotgun", (x, -21, 180), (0, .2, .98)), (0, 0, 1))
        for side in (-1, 1):
            seam = (0, -24 + side * 197, 202)
            first = lathe_normal("railgun", seam, (0, side, 0))
            self.assertIsNotNone(first)
            self.assertEqual(first, lathe_normal("railgun", seam, (0, side * .98, .2)))
        a = lathe_normal("rocketl", (1600, 146, 154), (0, .93, .36))
        b = lathe_normal("rocketl", (1600, 146, 154), (0, .24, .97))
        self.assertIsNotNone(a)
        self.assertEqual(a, b)
        self.assertAlmostEqual(math.sqrt(sum(x*x for x in a)), 1)


if __name__ == "__main__":
    unittest.main()
