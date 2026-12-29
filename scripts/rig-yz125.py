"""Blender 5 background build from the original quantized YZ125 GLB.
blender -b --factory-startup -P scripts/rig-yz125.py -- source.glb output.glb
The source is a fused scan. Cut by fork, axle and swingarm envelopes in metres,
simplify in Blender and retain the original embedded WebP material without re-encoding.
"""
import bpy
import bmesh
import copy
import json
from math import pi, cos, sin
import numpy as np
from pathlib import Path
import struct
import sys

src, dest = map(Path, sys.argv[sys.argv.index('--') + 1:])
raw = src.read_bytes()
size = struct.unpack_from('<I', raw, 12)[0]
source = json.loads(raw[20:20 + size])
binary = memoryview(raw)[28 + size:]
node = source['nodes'][0]
prim = source['meshes'][0]['primitives'][0]
assert len(source['meshes']) == 1 and 'scale' in node, 'Use the original YZ scan'

def array(i, width):
    a = source['accessors'][i]
    v = source['bufferViews'][a['bufferView']]
    dtype = np.dtype({5123: '<u2', 5125: '<u4'}[a['componentType']])
    return np.ndarray((a['count'], width), dtype, binary,
                      v.get('byteOffset', 0) + a.get('byteOffset', 0),
                      strides=(v.get('byteStride', dtype.itemsize * width), dtype.itemsize))

xyz = array(prim['attributes']['POSITION'], 3) * node['scale'] + node['translation']
uv = array(prim['attributes']['TEXCOORD_0'], 2) / 65535.
faces = array(prim['indices'], 1).reshape(-1, 3)
x, y, w = xyz[faces].mean(axis=1).T
x, y, w = -x, y + .55, np.abs(w)
front = np.hypot(x - .651, y - .292)
rear = np.hypot(x + .604, y - .288)
# The scan fuses spoke, rotor, caliper and lower-fork surfaces. Replace the whole
# wheel and lower-fork assembly instead of assigning fragments by distance.
tube_z = .4295 - .505 * (y - .65)
upper_fork = (abs(x - tube_z) < .033) & (w > .052) & (w < .114) & (y >= .588)
stub = (x > tube_z + .033) & (x < tube_z + .065) & (w > .052) & (w < .114) & (y >= .588) & (y <= .79)
arm = (x < -.16) & (x > -.70) & (w > .054) & (abs(y - (.29 + (x + .60) * .292)) < .073)
ids = np.zeros(len(faces), dtype=int)
ids[arm] = 1
ids[(((x > .378) & (y > .73) & (w < .136)) & ~stub) | upper_fork | ((y > .985) & (x > .116))] = 2
steer = ids == 2
tail = ((x < -.715) & (y > .60) & (w < .085)) | ((x < -.57) & (y > .842) & (w < .084))
ids[(rear < .298) | ((front < .328) & (y < .62)) | ((x > .36) & (y < .588)) |
    stub | tail | ((x > .36) & (y < .73) & ~steer)] = -1
seal_uv = (.031510, .016205)

out = {k: copy.deepcopy(source[k]) for k in ['materials', 'textures', 'images', 'samplers']}
out.update(asset={'version':'2.0','generator':'YZ125 / Blender decimate'},
           scene=0, scenes=[{'nodes':[]}], nodes=[], meshes=[], accessors=[], bufferViews=[],
           extensionsUsed=['KHR_texture_transform','EXT_texture_webp'], extensionsRequired=['EXT_texture_webp'])
payload = bytearray()
def view(data):
    idx = len(out['bufferViews'])
    out['bufferViews'].append(dict(buffer=0, byteOffset=len(payload), byteLength=len(data)))
    payload.extend(data)
    payload.extend(bytes(-len(payload) % 4))
    return idx

for image in out['images']:
    v = source['bufferViews'][image['bufferView']]
    start = v.get('byteOffset', 0)
    image['bufferView'] = view(binary[start:start+v['byteLength']])

def accessor(data, typ, component=5126):
    a = dict(bufferView=view(data.tobytes()), componentType=component, count=len(data), type=typ)
    if typ == 'VEC3':
        a.update(min=data.min(axis=0).tolist(), max=data.max(axis=0).tolist())
    out['accessors'].append(a)
    return len(out['accessors']) - 1

bpy.ops.wm.read_factory_settings(use_empty=True)
total = 0
for idx, name in enumerate(['Chassis','Swingarm','Steering']):
    tri = faces[ids == idx]
    points, remap = np.unique(xyz[tri.ravel()], axis=0, return_inverse=True)
    remap = remap.reshape(-1,3)
    # Quantization can collapse tiny scan triangles. Remove those before BMesh collapse.
    a,b,c = points[remap].transpose(1,0,2)
    keep = np.linalg.norm(np.cross(b-a,c-a),axis=1) > 1e-10
    tri, remap = tri[keep], remap[keep]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points.tolist(), [], remap.reshape(-1,3).tolist())
    mesh.update()
    mesh.validate(verbose=False)
    layer = mesh.uv_layers.new()
    layer.data.foreach_set('uv', uv[tri].astype(np.float32).ravel())
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    bpy.context.view_layer.objects.active = obj
    mod = obj.modifiers.new('Ride LOD', 'DECIMATE')
    mod.ratio = .145
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)
    m = obj.data
    if name == 'Steering':
        # Cap the lower ends of the outer fork tubes with rubber dust seals.
        bm = bmesh.new()
        bm.from_mesh(m)
        uv_layer = bm.loops.layers.uv.active
        n_seg = 24
        n_len = (1.0 + .505 ** 2) ** .5
        e_z, e_y = 1.0 / n_len, .505 / n_len
        for side_x in (-.0805, .0805):
            rings = []
            for y_ring, r_ring in [(.580, .0192), (.580, .0265), (.584, .0272), (.593, .0266), (.595, .0248), (.595, .0192)]:
                z_c = .4295 - .505 * (y_ring - .65)
                ring = []
                for k in range(n_seg):
                    ang = 2 * pi * k / n_seg
                    vx = side_x + r_ring * cos(ang)
                    vy = y_ring + r_ring * sin(ang) * e_y
                    vz = z_c + r_ring * sin(ang) * e_z
                    ring.append(bm.verts.new((-vz, vy - .55, vx)))
                rings.append(ring)
            new_faces = []
            for j in range(len(rings)):
                r0, r1 = rings[j], rings[(j + 1) % len(rings)]
                for k in range(n_seg):
                    kn = (k + 1) % n_seg
                    f = bm.faces.new((r0[k], r0[kn], r1[kn], r1[k]))
                    f.smooth = (0 < j < len(rings) - 1)
                    for loop in f.loops:
                        loop[uv_layer].uv = seal_uv
                    new_faces.append(f)
            bmesh.ops.recalc_face_normals(bm, faces=new_faces)
        bm.to_mesh(m)
        bm.free()
        m.update()
    m.calc_loop_triangles()
    loops = np.empty(len(m.loop_triangles)*3, np.int32)
    m.loop_triangles.foreach_get('loops', loops)
    vi = np.empty(len(m.loops), np.int32)
    m.loops.foreach_get('vertex_index', vi)
    xy = np.empty(len(m.loops)*2, np.float32)
    m.uv_layers.active.data.foreach_get('uv', xy)
    pos = np.empty(len(m.vertices)*3, np.float32)
    normal = np.empty_like(pos)
    m.vertices.foreach_get('co', pos)
    m.vertices.foreach_get('normal', normal)
    # Preserve discontinuous UVs at seams while sharing normals across them.
    unique, indices = np.unique(np.column_stack([vi[loops],xy.reshape(-1,2)[loops]]),
                                axis=0, return_inverse=True)
    ix = unique[:,0].astype(int)
    attrs = dict(POSITION=accessor(pos.reshape(-1,3)[ix], 'VEC3'),
                 NORMAL=accessor(normal.reshape(-1,3)[ix], 'VEC3'),
                 TEXCOORD_0=accessor(unique[:,1:].astype(np.float32), 'VEC2'))
    out['meshes'].append(dict(name=name, primitives=[dict(attributes=attrs, material=0,
                             indices=accessor(indices.ravel().astype('<u4'), 'SCALAR', 5125))]))
    out['nodes'].append(dict(name=name, mesh=idx))
    out['scenes'][0]['nodes'].append(idx)
    total += len(loops)//3
    print(name, len(loops)//3, flush=True)

sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))
from wheel_parts import build_wheels
total += build_wheels(out, accessor)

out['buffers'] = [dict(byteLength=len(payload))]
meta = json.dumps(out, separators=(',', ':')).encode()
meta += b' ' * (-len(meta) % 4)
dest.write_bytes(struct.pack('<4sIII4s', b'glTF', 2, 28+len(meta)+len(payload), len(meta), b'JSON')
                 + meta + struct.pack('<I4s',len(payload),b'BIN\0') + payload)
print('TOTAL', total, 'triangles')
