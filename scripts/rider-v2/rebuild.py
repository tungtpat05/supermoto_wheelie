"""Build fitted watertight clothing panels, skin weights and a new UV atlas."""
import json
import numpy as np
import cv2
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree

from source import OUT, read_scan

scan, normals, colors, uv_scan, source, triangles = read_scan()
X, Y, Z = scan.T
X = abs(X)
# Reject the blue tank, bike plastics, fork, helmet and metal below the soles.
mask = (Y > 337) & (Y < 1380) & (Z < 290) & (Z > -344)
mask &= (Y > 850) | ((X > 107) & (Z < 176) & (Z > -220))
mask &= (colors[:, 2].astype(float) < colors[:, 0]+24.) & (abs(colors[:, 0]*1.-colors[:, 1]) < 28)
# Local UV derivatives of the source triangles preserve fine lettering between
# scan samples. Don't extrapolate across atlas islands or past the scan edge.
triangles = triangles[mask[triangles].all(axis=1)]
adjacent = np.zeros(len(scan), np.int32)
adjacent[triangles.T] = np.arange(len(triangles))
tri = triangles[adjacent[mask]]
edge = scan[tri[:, 1:]]-scan[tri[:, :1]]
texel = uv_scan[tri[:, 1:]]-uv_scan[tri[:, :1]]
cross = np.cross(edge[:, 0], edge[:, 1])
area = np.maximum(np.sum(cross**2, axis=1, keepdims=True), 1.e-7)
inverse = np.stack([np.cross(edge[:, 1], cross), np.cross(cross, edge[:, 0])], axis=2)
gradient = (inverse @ texel)/area[:, :, None]
scan, normals, colors, uv_scan = scan[mask], normals[mask], colors[mask], uv_scan[mask]
del triangles, tri, edge, texel, cross, inverse, area
tree = cKDTree(scan)
atlas = np.full((2048, 2048, 3), 25, np.uint8)
detail = np.full_like(atlas, [128, 128, 255])
verts, faces, weights, uv, bones = [], [], [], [], {}
A = np.asarray
pi = np.pi


# Fit the boot after texture transfer, so the artwork stays on the same panels.
# The scan has a 30 degree shin rake. A 19 degree toe drop leaves 11 degrees
# of forward rake relative to the sole, including when the rider stands up.
ANKLE = [161, 423, -109]
KNEE = [181, 759, 85]


def shape_knee(p, t, b):
    # Front and back contours in scan space (ring, front Y/Z, back Y/Z, half width).
    # Follow the thigh to a short rounded patella, then taper into the rigid cuff.
    # Keep the original UVs so the white chevron folds over the new contour.
    profile = np.array([
        [6, 906, -22, 766, -68, 63],
        [7, 886, 20, 755, -36, 61],
        [8, 866, 67, 750, -6, 60],
        [9, 843, 113, 745, 14, 59],
        [9.6, 825, 143, 741, 20, 59],
        [10, 806, 157, 738, 18, 59],
        [10.3, 790, 158, 735, 14, 59],
        [11, 747, 146, 727, 3, 58],
        [12, 700, 120, 711, -15, 56],
        [13, 660, 92, 689, -35, 54],
        [14, 630, 68, 666, -48, 51],
        [15, 601, 47, 641, -59, 48],
    ])
    front_y, front_z, back_y, back_z, width = PchipInterpolator(
        profile[:, 0], profile[:, 1:])(np.maximum(t, 6)).T
    amount = np.clip((t-6)/2, 0, 1)
    amount = (amount**2*(3-2*amount))[:, None]
    across = (b+1)*.5
    for i, (front, back) in enumerate([(front_y, back_y), (front_z, back_z)], 1):
        target = back[:, None] + (front-back)[:, None]*across
        p[:, :, i] += amount*(target-p[:, :, i])
    x = p[:, :, 0]
    dx = x-x.mean(axis=1, keepdims=True)
    x += amount*dx*(width[:, None]/np.max(abs(dx), axis=1, keepdims=True)-1)


def fit_foot(points):
    result = np.array(points, dtype=float)
    c, s = np.cos(np.radians(19)), np.sin(np.radians(19))
    result[..., 1:] = (result[..., 1:]-ANKLE[1:]) @ [[c, s], [-s, c]] + ANKLE[1:]
    return result


def fit_cuff(p, centers, angles):
    # Keep the padded rim, taper and buckles while aligning each section
    # perpendicular to a straight shell running up the shin.
    rake = np.arctan2(KNEE[2]-ANKLE[2], KNEE[1]-ANKLE[1])
    angle = rake + np.pi/2 - np.radians(angles[:, None])
    c, s = np.cos(angle), np.sin(angle)
    y, z = (p[:, :, 1:] - centers[:, None, 1:]).transpose(2, 0, 1)
    height = centers[:, 1:2] - ANKLE[1]
    p[:, :, 1] = centers[:, 1:2] + y*c - z*s
    p[:, :, 2] = ANKLE[2] + height*np.tan(rake) + y*s + z*c
    return p


def unit(v):
    return v / np.maximum(1.e-8, np.linalg.norm(v, axis=-1, keepdims=True))


def directions(p):
    u = np.roll(p, -1, 1) - np.roll(p, 1, 1)
    v = np.gradient(p, axis=0)
    n = unit(np.cross(u, v))
    if np.mean(np.sum(n*(p-p.mean(axis=1, keepdims=True)), axis=-1)) < 0:
        n *= -1
    return unit(u), unit(v), n


def transfer(p, box, base, fit, name):
    # At occluded areas keep the constructed inner panel. Limit displacement
    # and reject back-facing samples so a nearby limb cannot weld to this one.
    _, _, n = directions(p)
    d, i = tree.query(p, workers=4)
    offset = np.sum((scan[i]-p)*n, axis=2)
    confidence = np.clip((np.sum(n*normals[i], axis=2)-.3)*1.8, 0, 1)
    influence = confidence * np.clip((26-d)/10, 0, 1)
    displacement = np.clip(offset, -fit, fit)*influence
    displacement[[0, -1]] = 0
    smoothed = cv2.GaussianBlur(np.pad(displacement, ((0, 0), (2, 2)), 'wrap'), (5, 5), .88)[:, 2:-2]
    move = n*smoothed[:, :, None]
    if name in ('jersey', 'seat'):
        move[:, :, 1] = 0
    if name == 'shoe':
        move[:5] = 0
    if name == 'trousers':
        move[37:54] *= .32
    p = p+move
    u, v, n = directions(p)
    x, y, w, h = box
    xx, yy = np.meshgrid(np.linspace(0, p.shape[1], w, dtype='f'),
                         np.linspace(0, p.shape[0]-1, h, dtype='f'))

    def grid(a):
        return cv2.remap(np.concatenate([a, a[:, :1]], axis=1).astype('f'), xx, yy, cv2.INTER_LINEAR)
    q, normal = grid(p), unit(grid(n))
    dist, idx = tree.query(q, k=3, workers=6)
    alignment = (normals[idx]*normal[:, :, None, :]).sum(axis=3)
    score = np.clip((alignment-.16)*2.2, 0, 1)/(dist**2+1)
    f = score / np.maximum(score.sum(axis=2, keepdims=True), 1.e-8)
    shade = (colors[idx]*f[:, :, :, None]).sum(axis=2)
    near = idx[:, :, 0]
    residual = q-scan[near]
    duv = np.einsum('ijk,ijkl->ijl', residual, gradient[near])
    st = ((uv_scan[near]+duv) % 1)*source.shape[1::-1]-.5
    sharp = cv2.remap(source, st.astype('f'), None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_WRAP)
    confidence = np.clip(1.3-np.linalg.norm(duv, axis=2)*1200, 0, .82)[:, :, None]
    shade = sharp*confidence+shade*(1-confidence)
    fade = np.clip((31-dist[:, :, 0])/13, 0, 1)*np.clip((alignment.max(axis=2)-.18)*2., 0, 1)
    if name == 'trousers':
        fade *= np.clip((abs(q[:, :, 0])-104)/19, 0, 1)
    if name in ('boot', 'shoe'):
        fade *= np.clip((abs(q[:, :, 0])-104)/15, 0, 1)
    fade = cv2.GaussianBlur(fade, (7, 7), 1.25)[:, :, None]
    albedo = shade*fade + A(base)*(1-fade)
    if name == 'shoe':
        # A continuous rubber outsole and clean toe over the unscanned underside.
        blend = np.clip((q[:, :, 1:2]-353)/4, 0, 1)
        toe = np.clip((q[:, :, 2:3]-14)/21, 0, 1)
        albedo = (albedo*(1-toe)+toe*206)*blend+(1-blend)*[36, 34, 36]
    if name == 'boot':
        albedo[:14] = albedo[:14]*.24 + 18
    if name == 'jersey':
        albedo[q[:, :, 1]>1350] = [29, 28, 32]
    # Bake the high-density scan normals into the low-poly UV tangent frame.
    projected = unit((normals[idx]*f[:, :, :, None]).sum(axis=2))
    delta = (projected-normal)*fade
    tangent = unit(grid(u))
    down = unit(grid(v)-tangent*(grid(v)*tangent).sum(axis=2, keepdims=True))
    xy = np.stack([(delta*tangent).sum(axis=2), -(delta*down).sum(axis=2)], axis=2)
    nm = unit(np.dstack([np.clip(xy, -.6, .6)*.62, np.ones((h, w))]))
    for target, pixels in [(atlas, albedo), (detail, (nm+1)*127.5)]:
        target[y-5:y+h+5, x-5:x+w+5] = np.pad(pixels, ((5, 5), (5, 5), (0, 0)), 'edge')
    return p


def bone(name, parent, start, end):
    bones[name] = (parent, start, end)


def loft(name, sections, res, box, paint, *, side=1, axis='vertical', base=(26, 25, 28),
         fit=9, power=1, seam=0):
    """Closed quad loft. Knots are x,y,z, width, depth and section angle(s)."""
    count, around = res
    t = np.linspace(0, len(sections)-1, count)
    data = PchipInterpolator(np.arange(len(sections)), sections)(t)
    center = data[:, :3]
    angle = np.linspace(0, 2*pi, around, endpoint=False)+seam
    a, b = np.cos(angle), np.sin(angle)
    a, b = [np.sign(m)*abs(m)**power for m in (a, b)]
    if name == 'trousers':
        # Preserve clearance on the inside of the folded knee.
        b = b[None, :]*(1-.22*np.maximum(-b, 0)*np.exp(-((t[:, None]-10.5)/2.2)**2))
    if axis == 'sleeve':
        yaw, elev = np.radians(data[:, 5:].T)
        u = np.stack([np.cos(yaw), yaw*0, -np.sin(yaw)], axis=1)
        v = np.stack([np.sin(elev)*np.sin(yaw), np.cos(elev), np.sin(elev)*np.cos(yaw)], axis=1)
    else:
        theta = np.radians(data[:, 5]) if data.shape[1] > 5 else np.full(count, pi/2)
        u = np.tile([1, 0, 0], (count, 1))
        v = np.stack([theta*0, np.cos(theta), np.sin(theta)], axis=1)
    p = center[:, None, :] + (u*data[:, 3:4])[:, None, :]*a[None, :, None] + (v*data[:, 4:5])[:, None, :]*b[..., None]
    p[:, :, 0] *= side
    if box:
        p = transfer(p, box, base, fit, name)
        x, y, w, h = box
    else:
        x, y, w, h = 15, 2015, 4, 4
    if name == 'trousers':
        shape_knee(p, t, np.sin(angle))
    if name == 'boot':
        p = fit_cuff(p, center, data[:, 5])
    if name == 'shoe':
        p = fit_foot(p)
    if name == 'neck':
        x, y, w, h = 40, 1960, 50, 40
        atlas[1930:2030, 30:120] = [160, 117, 90]
    start = len(verts)
    verts.extend(p.reshape(-1, 3).tolist())
    for j in range(count):
        for k in range(around):
            weights.append(paint(t[j], p[j, k]))
            if j == 0:
                continue
            i = start+(j-1)*around
            l = (k+1) % around
            faces.append([i+k, i+l, i+l+around, i+k+around])
            for du, dv in [(0, -1), (1, -1), (1, 0), (0, 0)]:
                uv.append([(x+.5+(w-1)*(k+du)/around)/2048, 1-(y+.5+(h-1)*(j+dv)/(count-1))/2048])
    for j in [0, count-1]:
        c = len(verts)
        verts.append(p[j].mean(axis=0).tolist())
        weights.append(paint(t[j], p[j].mean(axis=0)))
        for k in range(around):
            faces.append([c, start+j*around+k, start+j*around+(k+1) % around])
            uv.extend([[.008, .016]]*3)


def blend(value, knots):
    if value <= knots[0][0]:
        return {knots[0][1]: 1}
    for (a, i), (b, j) in zip(knots, knots[1:]):
        if value <= b:
            if i == j:
                return {i: 1}
            f = (value-a)/(b-a)
            f = f*f*(3-2*f)
            return {i: 1-f, j: f}
    return {knots[-1][1]: 1}


bone('Hips', None, [0, 887, -203], [0, 985, -202])
bone('Lumbar', 'Hips', [0, 985, -202], [0, 1085, -199])
bone('Spine', 'Lumbar', [0, 1085, -199], [0, 1175, -192])
bone('Chest', 'Spine', [0, 1175, -192], [0, 1328, -177])
bone('Neck', 'Chest', [0, 1328, -177], [0, 1390, -153])
bone('HelmetPivot', 'Neck', [0, 1390, -153], [0, 1480, -125])


def jersey(t, p):
    x, y, z = p
    w = blend(y, [(939, 'Hips'), (1034, 'Lumbar'), (1140, 'Spine'), (1215, 'Chest')])
    f = np.clip((abs(x)-80)/115, 0, 1)*np.clip((y-1150)/65, 0, 1)
    if f:
        w = {k: v*(1-f) for k, v in w.items()}
        w['Clavicle_'+('L' if x > 0 else 'R')] = f
    return w


loft('jersey', [
    [0, 941, -193, 116, 107], [0, 957, -195, 138, 120], [0, 968, -201, 142, 133],
    [0, 993, -203, 139, 131], [0, 1017, -204, 141, 133], [0, 1050, -205, 133, 129],
    [0, 1080, -204, 135, 128], [0, 1110, -198, 148, 130], [0, 1150, -192, 162, 129],
    [0, 1190, -187, 177, 128], [0, 1230, -186, 188, 122], [0, 1270, -185, 195, 114],
    [0, 1300, -185, 193, 104], [0, 1320, -190, 181, 91], [0, 1341, -190, 151, 77],
    [0, 1361, -184, 102, 65], [0, 1370, -178, 72, 53]
], (72, 92), (8, 8, 1000, 565), jersey, power=.86, fit=13)

loft('neck', [[0, 1320, -177, 66, 69], [0, 1354, -170, 63, 64],
              [0, 1380, -158, 57, 61], [0, 1420, -150, 58, 61], [0, 1440, -147, 53, 52]],
     (14, 40), None, lambda t, p: blend(t, [(0, 'Chest'), (1.6, 'Neck'), (3, 'HelmetPivot')]))

loft('seat', [
    [0, 795, -193, 72, 64], [0, 805, -190, 97, 86], [0, 824, -190, 125, 108],
    [0, 857, -190, 146, 124], [0, 902, -188, 152, 129], [0, 951, -188, 145, 123],
    [0, 987, -196, 126, 118], [0, 998, -200, 116, 102]
], (32, 68), (8, 589, 1000, 272), lambda t, p: {'Hips': 1}, power=.88, fit=8)


for side, suffix, column in [(1, '_L', 0), (-1, '_R', 1)]:
    def joint(name, parent, a, b):
        bone(name+suffix, parent+suffix if parent not in ('Chest', 'Hips') else parent,
             [side*a[0], *a[1:]], [side*b[0], *b[1:]])

    shoulder, elbow, wrist, grip = [180, 1260, -174], [340, 1124, -83], [371, 1062, 153], [374, 1030, 231]
    joint('Clavicle', 'Chest', [55, 1280, -180], shoulder)
    joint('UpperArm', 'Clavicle', shoulder, elbow)
    joint('Forearm', 'UpperArm', elbow, wrist)
    joint('Elbow', 'UpperArm', elbow, [348, 1115, -45])
    joint('Twist', 'Forearm', [355, 1093, 35], wrist)
    joint('Hand', 'Forearm', wrist, grip)
    joint('Grip', 'Hand', grip, [374, 1010, 231])
    joint('Fingers', 'Hand', [374, 1052, 248], [374, 1015, 246])
    joint('Thumb', 'Hand', [344, 1049, 199], [344, 1012, 224])
    hip, knee, ankle = [92, 868, -198], KNEE, ANKLE
    joint('Thigh', 'Hips', hip, knee)
    joint('Shin', 'Thigh', knee, ankle)
    joint('Knee', 'Thigh', knee, [180, 724, 66])
    toe = fit_foot([161, 375, 0])
    joint('Foot', 'Shin', ankle, toe)
    joint('Toe', 'Foot', toe, fit_foot([161, 367, 36]))
    joint('Sole', 'Foot', fit_foot([161, 339, -82]), fit_foot([161, 339, -42]))

    def paint(knots):
        return lambda t, p: blend(t, [(a, k+suffix if k != 'Hips' else k) for a, k in knots])

    loft('sleeve', [
        [135, 1269, -180, 49, 45, 87, 7], [163, 1266, -178, 66, 64, 86, 13],
        [190, 1259, -174, 74, 72, 83, 21], [221, 1246, -168, 73, 74, 80, 31],
        [252, 1221, -158, 73, 69, 74, 37], [279, 1196, -144, 68, 66, 68, 43],
        [307, 1168, -127, 64, 60, 57, 43], [326, 1144, -106, 59, 57, 43, 41],
        [341, 1125, -78, 56, 54, 29, 32], [352, 1116, -46, 49, 54, 15, 22],
        [360, 1111, -10, 46, 51, 9, 17], [365, 1102, 26, 43, 48, 6, 17],
        [368, 1091, 66, 39, 42, 5, 17], [370, 1080, 102, 39, 37, 4, 15],
        [372, 1073, 128, 39, 34, 4, 13], [373, 1068, 148, 37, 32, 3, 12],
        [373, 1066, 159, 34, 29, 2, 10]
    ], (67, 58), (8+column*510, 877, 490, 765),
        paint([(1, 'Clavicle'), (4.2, 'UpperArm'), (6.3, 'UpperArm'), (8, 'Elbow'),
               (9.7, 'Forearm'), (11, 'Forearm'), (14, 'Twist'), (16, 'Hand')]),
        side=side, axis='sleeve', seam=pi, fit=11)

    loft('trousers', [
        [75, 876, -252, 44, 48, 6], [88, 874, -222, 62, 62, 9],
        [99, 868, -194, 66, 79, 12], [113, 862, -158, 68, 83, 13],
        [127, 854, -120, 66, 82, 14], [141, 845, -82, 64, 79, 16],
        [154, 836, -45, 63, 76, 18], [166, 823, -8, 61, 74, 22],
        [173, 810, 26, 60, 73, 29], [179, 791, 57, 60, 70, 43],
        [181, 765, 79, 59, 70, 64], [180, 734, 83, 59, 72, 90],
        [178, 703, 72, 57, 75, 109], [176, 677, 54, 57, 71, 119],
        [174, 651, 36, 56, 66, 120], [171, 624, 19, 51, 59, 120]
    ], (66, 62), (1024+column*512, 8, 492, 710),
        paint([(0, 'Hips'), (4, 'Thigh'), (8, 'Thigh'), (10, 'Knee'), (12.3, 'Shin')]),
        side=side, seam=pi, fit=11)

    loft('boot', [
        [177, 687, 57, 56, 69, 115], [177, 681, 54, 66, 82, 115],
        [176, 669, 45, 70, 83, 114], [174, 647, 28, 70, 81, 114],
        [172, 617, 5, 66, 80, 112], [169, 584, -24, 59, 74, 111],
        [165, 551, -49, 54, 72, 109], [164, 520, -69, 50, 67, 107],
        [162, 491, -92, 48, 67, 103], [161, 462, -106, 46, 67, 97],
        [161, 432, -114, 45, 68, 92], [161, 403, -114, 43, 66, 90],
        [161, 383, -113, 39, 58, 90]
    ], (42, 54), (1024+column*512, 734, 492, 492),
        paint([(0, 'Foot')]), side=side, base=(190, 187, 183), seam=pi, fit=8)

    loft('shoe', [
        [161, 339, -82, 43, 106], [161, 343, -82, 49, 111],
        [161, 351, -82, 51, 117], [161, 357, -82, 52, 119],
        [161, 361, -82, 51, 118], [161, 369, -83, 51, 118],
        [161, 383, -85, 51, 116], [161, 396, -89, 49, 105],
        [161, 408, -99, 47, 87], [161, 422, -107, 46, 74],
        [161, 445, -114, 43, 66], [161, 458, -115, 38, 53]
    ], (31, 60), (1024+column*512, 1242, 492, 306),
        paint([(0, 'Foot')]),
        side=side, base=(185, 182, 180), power=.73, fit=4, seam=pi)

    # Form the glove around a 30 mm grip. The knuckles, thumb and curled
    # fingers follow hand space. The grip centre is an independent marker.
    loft('glove', [
        [373, 1068, 136, 31, 27, 0], [373, 1066, 147, 37, 31, 0],
        [373, 1064, 157, 38, 31, 0], [373, 1062, 171, 37, 28, 0],
        [373, 1061, 189, 40, 28, 0], [374, 1063, 206, 44, 25, 0],
        [374, 1066, 224, 46, 19, 0], [374, 1064, 240, 46, 17, 0],
        [374, 1059, 250, 43, 13, 0], [374, 1056, 256, 37, 7, 0]
    ], (26, 44), (1024+column*512, 1564, 492, 286),
        paint([(0, 'Hand')]), side=side, fit=3, power=.85, seam=pi)

    for finger, x in enumerate([342, 364, 386, 406]):
        radius = [11.3, 11.4, 10.8, 9.6][finger]
        sections = []
        for a in np.linspace(.8, -1.98+.08*finger, 11):
            r = radius*(.58 if a < -1.65 else 1)
            sections.append([x, 1030+28*np.sin(a), 231+28*np.cos(a), r, r, 90-np.degrees(a)])
        loft('finger', sections, (16, 14), None, paint([(0, 'Hand'), (4, 'Fingers')]), side=side)
    loft('thumb', [[347, 1060, 181, 12, 12, 45], [341, 1047, 193, 16, 16, 67],
                   [340, 1032, 201, 15, 13, 77], [341, 1015, 207, 13, 12, 59],
                   [345, 1005, 218, 11, 11, 30], [348, 1004, 226, 6, 6, 10]],
         (21, 16), None, paint([(0, 'Hand'), (2, 'Thumb')]), side=side)

print(len(verts), 'vertices', sum(len(f)-2 for f in faces), 'triangles', len(bones), 'bones')
for key, image in [('fox', atlas), ('normal', detail)]:
    cv2.imwrite(str(OUT/(key+'.png')), image[:, :, ::-1])
(OUT/'mesh.json').write_text(json.dumps(dict(verts=verts, faces=faces, uv=uv,
                                             weights=weights, bones=bones)))


