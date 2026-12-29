"""Blender geometry for rig-yz125.py. Model in axle coordinates, metres.
u forward, v up, t left. Nodes are exported with the scan's axes and origin.
"""
import bpy
import numpy as np
import bmesh
from math import pi, cos, sin
from mathutils import Vector

def build_wheels(out, accessor):
    total = 0
    rubber, alloy, steel, black, blue, bronze, chrome, white, yz_blue = range(1,10)
    for label, color, metal, rough in [
        ('Tread', (.012,.014,.017), .02,.86), ('Machined aluminium', (.49,.53,.59), .69,.29),
        ('Rotor steel', (.43,.42,.39), .74,.35), ('Graphite', (.031,.037,.049), .42,.43),
        ('Anodized cobalt', (.013,.055,.51), .58,.25), ('Caliper', (.42,.217,.067), .56,.36),
        ('Fork chrome', (.78,.80,.84), .95,.12), ('Fork guard', (.96,.97,.99), .02,.26),
        ('Yamaha blue', (.008,.035,.44), .05,.26)
    ]:
        out['materials'].append(dict(name=label,pbrMetallicRoughness=dict(
            baseColorFactor=[*color,1],metallicFactor=metal,roughnessFactor=rough)))

    verts, polys = [], []
    def polar(r,a,t):
        return Vector((r*cos(a), r*sin(a), t))

    def shell(rows, close_rows=False, smooth=False):
        start = len(verts)
        for row in rows:
            verts.extend(row)
        n = len(rows[0])
        for j in range(len(rows) if close_rows else len(rows)-1):
            for k in range(n):
                a = start + j*n
                b = start + ((j+1)%len(rows))*n
                l = (k+1)%n
                polys.append(((a+k,b+k,b+l,a+l),smooth))
        if not close_rows:
            polys.extend([(tuple(range(start,start+n)),False),
                          (tuple(range(len(verts)-n,len(verts))),False)])

    def lathe(profile, count=64, smooth=True):
        shell([[polar(r,2*pi*i/count,t) for r,t in profile] for i in range(count)],True,smooth)

    def ring(r,R,t,width,count=64):
        d = width/2
        lathe([(r,t-d),(R,t-d),(R,t+d),(r,t+d)],count,False)

    def beam(a,b,r,depth=None,n=10, bevel=0):
        a,b = Vector(a),Vector(b)
        axis = (b-a).normalized()
        s = axis.cross(Vector((0,0,1)))
        if s.length < .01:
            s = axis.cross(Vector((0,1,0)))
        s.normalize()
        t = axis.cross(s)
        if depth:
            l,h = r,depth
            c = min(bevel,l*.8,h*.8)
            xy = [(-l,-h),(l,-h),(l,h),(-l,h)] if not c else [
                (-l+c,-h),(l-c,-h),(l,-h+c),(l,h-c),(l-c,h),(-l+c,h),(-l,h-c),(-l,-h+c)]
        else:
            xy = [(r*cos(i*2*pi/n),r*sin(i*2*pi/n)) for i in range(n)]
        shell([[o+s*x+t*y for x,y in xy] for o in (a,b)],smooth=not depth and n>8)

    def bolt(u,v,t,r,d,n=6):
        beam((u,v,t-d/2),(u,v,t+d/2),r,n=n)

    def emit(name,material,prefix=None):
        nonlocal total
        name = (side if prefix is None else prefix)+name
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata([(-ax-u,ay+v-.55,t) for u,v,t in verts],[],[p for p,_ in polys])
        mesh.update()
        for p,(_,smooth) in zip(mesh.polygons,polys):
            p.use_smooth = smooth
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        bpy.context.collection.objects.link(bpy.data.objects.new(name,mesh))
        mesh.calc_loop_triangles()
        loops = np.empty(len(mesh.loop_triangles)*3,np.int32)
        mesh.loop_triangles.foreach_get('loops',loops)
        pos = np.empty(len(mesh.vertices)*3,np.float32)
        vi = np.empty(len(mesh.loops), np.int32)
        normals = np.empty(len(vi)*3,np.float32)
        mesh.vertices.foreach_get('co',pos)
        mesh.loops.foreach_get('vertex_index',vi)
        mesh.corner_normals.foreach_get('vector',normals)
        data,index = np.unique(np.column_stack([pos.reshape(-1,3)[vi[loops]],
                               normals.reshape(-1,3)[loops]]),axis=0,return_inverse=True)
        attrs = dict(POSITION=accessor(data[:,:3],'VEC3'),NORMAL=accessor(data[:,3:],'VEC3'))
        idx = len(out['nodes'])
        out['meshes'].append(dict(name=name,primitives=[dict(attributes=attrs,material=material,
                             indices=accessor(index.ravel().astype('<u4'),'SCALAR',5125))]))
        out['nodes'].append(dict(name=name,mesh=idx))
        out['scenes'][0]['nodes'].append(idx)
        total += len(loops)//3
        print(name,len(loops)//3,flush=True)
        verts.clear()
        polys.clear()

    for front_wheel in (True,False):
        side,ax,ay,radius,rim,width,disc,hand = (
            ('Front',.651,.292,.301,.226,.043,.115,1) if front_wheel else
            ('Rear',-.604,.288,.289,.197,.059,.098,-1))
        # Rounded carcass and five interleaved rows of individual tread blocks.
        top = radius-.010
        profile = [(rim-.004,.60*width),(rim+.012,.83*width),(top-.033,width),
                   (top-.016,.95*width),(top-.004,.63*width),(top,.28*width)]
        lathe(profile+[(r,-t) for r,t in reversed(profile)],96)
        for j in range(-2,3):
            for k in range(52):
                a = (k+(j%2)*.5)*pi/26
                h = radius-[.0005,.004,.018][abs(j)]
                v = width*j*.385
                b = polar(h-.007,a,v)
                tangent = polar(.012,a+pi/2, (.002 if j>=0 else -.002))
                beam(b-tangent,b+tangent,.0068,width*.187,bevel=.0018)
        emit('Tyre',rubber)

        for sign in [-1,1]:
            ring(rim-.014,rim+.005,sign*width*.60,.006,80)
            ring(.027,.041,sign*.027,.008,36)
        ring(rim-.016,rim-.007,0,width*1.2,80)
        ring(.012,.028,0,.092,36)
        emit('Rim',blue)

        for j in range(36):
            a = j*pi/18
            t = (-1 if j%2 else 1)
            hub = polar(.035,a+(.54 if j%4<2 else -.54),t*.03)
            end = polar(rim-.01,a,t*.005)
            beam(hub,end,.00165,n=6)
            beam(end.lerp(hub,.075),end,.0033,n=6)
        ring(.012,.022,0,.129,32)
        for j in range(6):
            a=j*pi/3
            bolt(.034*cos(a),.034*sin(a),hand*.059,.005,.014)
        emit('Spokes',alloy)

        # Vented friction track and curved six-arm carrier, centred on the axle.
        t = hand*.056
        ring(.019,.042,t,.005,48)
        ring(disc-.025,disc-.015,t,.004,96)
        ring(disc-.008,disc,t,.004,96)
        for j in range(36):
            a = j*pi/18
            beam(polar(disc-.016,a,t),polar(disc-.007,a,t),.005,.002)
            if j%6==0:
                beam(polar(.038,a,t),polar(disc-.02,a+.31,t),.008,.0025)
        emit('Disc',steel)
        if not front_wheel:
            ring(.021,.041,.069,.007,42)
            ring(.088,.099,.069,.007,84)
            for j in range(42):
                a = j*pi/21
                beam(polar(.098,a,.069),polar(.105,a,.069),.0035,.003)
                if j%7==0:
                    beam(polar(.038,a,.069),polar(.091,a+.23,.069),.006,.003)
            emit('Sprocket',steel)

        # Stationary axle, telescoping chrome stanchions, leading-axle fork lugs and white guards.
        rake = .505
        fork_x = .0805
        fork_u0 = -.0407
        n_len = (1.0 + rake*rake)**.5
        nu, nv = 1.0/n_len, rake/n_len
        def fork_pt(v, dfwd=0.0, t=0.0):
            return (fork_u0 - rake*v + dfwd*nu, v + dfwd*nv, t)

        if front_wheel:
            for s in [-1,1]:
                beam(fork_pt(.015, 0.0, s*fork_x), fork_pt(.440, 0.0, s*fork_x), .0195, n=24)
            emit('Slider', chrome, prefix='')

        bolt(0,0,0,.012,.200,20)
        for s in [-1,1]:
            bolt(0,0,s*.085,.021,.026,20)
            if front_wheel:
                beam(fork_pt(-.004, 0.0, s*fork_x), fork_pt(.078, 0.0, s*fork_x), .0235, n=24)
                beam((-.040,.006,s*fork_x), (.002,0.0,s*fork_x), .019, .020, bevel=.006)
                beam((-.026,-.014,s*fork_x), (.008,-.016,s*fork_x), .012, .011, bevel=.004)
                beam(fork_pt(.025,.018,s*fork_x), fork_pt(.038,.027,s*fork_x), .012, .014, bevel=.004)
            else:
                beam((-.019,-.002,s*.091),(.319,.089,s*.084),.022,.013,bevel=.004)
        emit('Axle',alloy)
        if front_wheel:
            thick = .0045
            stations = [
                (.018, .022, .026, .032, .016, .012),
                (.058, .032, .036, .035, .014, .006),
                (.245, .031, .035, .035, .014, .006),
                (.308, .025, .029, .036, .018, .012),
            ]
            for s in [-1,1]:
                rows = []
                for v, wi, wo, df, dwi, dwo in stations:
                    profile = [
                        (dwi, -wi),
                        ((dwi+df)*.55, -wi*.86),
                        (df*.96, -wi*.42),
                        (df, 0.0),
                        (df*.96, wo*.42),
                        ((dwo+df)*.55, wo*.86),
                        (dwo, wo),
                        (dwo+.002, wo-thick),
                        ((dwo+df)*.55-thick*.5, (wo-thick)*.86),
                        (df*.96-thick, (wo-thick)*.42),
                        (df-thick, 0.0),
                        (df*.96-thick, -(wi-thick)*.42),
                        ((dwi+df)*.55-thick*.5, -(wi-thick)*.86),
                        (dwi+.002, -(wi-thick)),
                    ]
                    rows.append([Vector(fork_pt(v, d, s*(fork_x + dt))) for d, dt in profile])
                shell(rows, close_rows=False, smooth=False)
            emit('Guard', white)
        else:
            # Exact outer tangent chain loop between rear sprocket (R=.102) and front countershaft (.385,.095,r=.035).
            from math import atan2, acos
            r_rear, r_front = .102, .035
            uf, vf = .385, .095
            tc = atan2(vf, uf)
            alpha = acos((r_rear - r_front) / (uf*uf + vf*vf)**.5)
            a_top = tc + alpha
            a_bot = tc - alpha
            n_rear, n_front = 40, 18
            path = []
            for i in range(n_rear + 1):
                a = a_top + (2*pi + a_bot - a_top) * i / n_rear
                path.append((r_rear*cos(a), r_rear*sin(a), cos(a), sin(a)))
            for i in range(n_front + 1):
                a = a_bot + (a_top - a_bot) * i / n_front
                path.append((uf + r_front*cos(a), vf + r_front*sin(a), cos(a), sin(a)))

            # Continuous inner roller rail seated cleanly inside the tooth pitch circle.
            rail_prof = [(-.0030,-.0034),(.0030,-.0034),(.0030,.0034),(-.0030,.0034)]
            rows = []
            for u, v, nu, nv in path:
                rows.append([Vector((u + dr*nu, v + dr*nv, .069 + dt)) for dr, dt in rail_prof])
            shell(rows, close_rows=True, smooth=False)

            # Staggered outer/inner chain side plates straddling the sprocket teeth.
            cum = [0.0]
            for i in range(len(path)):
                u0, v0 = path[i][:2]
                u1, v1 = path[(i + 1) % len(path)][:2]
                cum.append(cum[-1] + ((u1-u0)**2 + (v1-v0)**2)**.5)
            total_len = cum[-1]
            n_links = round(total_len / (2*pi*r_rear / 42))
            step = total_len / n_links
            def sample_path(s):
                s %= total_len
                for i in range(len(path)):
                    if cum[i+1] >= s:
                        f = (s - cum[i]) / max(1e-9, cum[i+1] - cum[i])
                        u0, v0, nu0, nv0 = path[i]
                        u1, v1, nu1, nv1 = path[(i+1) % len(path)]
                        nu, nv = nu0 + (nu1-nu0)*f, nv0 + (nv1-nv0)*f
                        nl = (nu*nu + nv*nv)**.5
                        return u0+(u1-u0)*f, v0+(v1-v0)*f, nu/nl, nv/nl
                return path[0]

            for k in range(n_links):
                u0, v0, nu0, nv0 = sample_path(k * step)
                u1, v1, nu1, nv1 = sample_path((k + .88) * step)
                dt_mid = .0044 if k % 2 == 0 else .0054
                for sign in (-1, 1):
                    tc_lat = .069 + sign * dt_mid
                    beam((u0, v0, tc_lat), (u1, v1, tc_lat), .0050, .0008, bevel=.0015)
            emit('Chain',black)

            # Sleek tapered Yamaha YZ motocross rear fender (no under-tail light housing).
            def mx_pt(x, y, z):
                return Vector((z - ax, y - ay, x))
            fender_stations = [
                (-.520, .860, .056, .082, .022, .016, .000),
                (-.580, .863, .056, .082, .022, .016, .000),
                (-.660, .868, .052, .081, .020, .014, -.001),
                (-.750, .874, .046, .073, .015, .012, -.003),
                (-.850, .881, .036, .056, .009, .009, -.006),
                (-.940, .888, .025, .038, .004, .0055, -.010),
            ]
            f_rows = []
            for z, yt, tw, ow, de, thk, zc in fender_stations:
                prof = [
                    (-ow, yt - de, 0.0),
                    (-tw, yt - .002, zc * .4),
                    (0.0, yt, zc),
                    (tw, yt - .002, zc * .4),
                    (ow, yt - de, 0.0),
                    (ow - .003, yt - de - .004, 0.0),
                    (tw * .92, yt - thk, zc * .4),
                    (0.0, yt - thk + .002, zc),
                    (-tw * .92, yt - thk, zc * .4),
                    (-ow + .003, yt - de - .004, 0.0),
                ]
                f_rows.append([mx_pt(x, y, z + dz) for x, y, dz in prof])
            shell(f_rows, close_rows=False, smooth=False)
            emit('TailFender', yz_blue, prefix='')
        angle = 2.58 if front_wheel else .82
        center = polar(disc-.009,angle,t)
        tangent = polar(.039,angle+pi/2,0)
        for s in [-1,1]:
            pad = center+Vector((0,0,s*.011))
            beam(pad-tangent,pad+tangent,.017,.007,bevel=.004)
        bridge = center+polar(.016,angle,0)
        beam(bridge-tangent*.84,bridge+tangent*.84,.005,.018,bevel=.003)
        for s in [-1,1]:
            piston = center+tangent*s*.49
            bolt(piston.x,piston.y,t+hand*.019,.014,.012,16)
        emit('Caliper',bronze)
        beam((0,0,hand*.082),center+Vector((0,0,hand*.025)),.012,.005,bevel=.003)
        if front_wheel:
            beam(fork_pt(.056,-.014,hand*fork_x),center+Vector((0,0,hand*.025)),.012,.005,bevel=.003)
        for s in [-1,1]:
            bolt(0,0,s*.102,.014,.009)
            pin = center+tangent*s*.73
            bolt(pin.x,pin.y,t+hand*.027,.004,.009)
        emit('Bracket',black)

    return total
