"""Blender 5 background build from the original quantized YZ125 GLB.
blender -b --factory-startup -P scripts/rig-yz125.py -- source.glb output.glb
The source is a fused scan. Cut by fork, axle and swingarm envelopes in metres,
simplify in Blender and retain the original embedded WebP material without re-encoding.
"""
import bpy
import copy
import json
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
# Keep the brake caliper and axle ends off the spinning rims. The fork guards
# are wider than the stanchions and overlap the tyre in side projection.
fork = ((abs(x - (.641 - (y - .30) * .465)) < .076) & (w > .052) & (y > .235))
fork |= (front < .315) & ((w > .069) | ((w > .045) & (y > .323) & (x < .65)))
arm = (x < -.16) & (x > -.70) & (w > .054) & (abs(y - (.29 + (x + .60) * .292)) < .073)
arm |= (rear < .31) & (x > -.602) & (w > .053) & (y > .243) & (y < .435)
arm |= (rear < .30) & (rear > .126) & (w > .068) & (x > -.575)
ids = np.zeros(len(faces), dtype=int)
ids[(front < .312) & ~fork] = 1
ids[(rear < .295) & ~arm] = 2
ids[fork & (y < .57)] = 3
ids[arm] = 4
ids[((x > .378) & (y > .73)) | (fork & (y >= .57)) | ((y > .985) & (x > .116))] = 5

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
for idx, name in enumerate(['Chassis','FrontTyre','RearTyre','Slider','Swingarm','Steering']):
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
    mod.ratio = .14 if idx in (1,2) else .13
    mod.use_collapse_triangulate = True
    bpy.ops.object.modifier_apply(modifier=mod.name)
    m = obj.data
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

out['buffers'] = [dict(byteLength=len(payload))]
meta = json.dumps(out, separators=(',', ':')).encode()
meta += b' ' * (-len(meta) % 4)
dest.write_bytes(struct.pack('<4sIII4s', b'glTF', 2, 28+len(meta)+len(payload), len(meta), b'JSON')
                 + meta + struct.pack('<I4s',len(payload),b'BIN\0') + payload)
print('TOTAL', total, 'triangles')
