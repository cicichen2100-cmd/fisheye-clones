"""单个物品透明 PNG → 12 秒无声浮雕动画。Blender 4.3 后台执行。"""
import argparse
from math import sin, cos, pi, radians
from pathlib import Path
import shutil
import sys
import tempfile

import bpy
import numpy as np
from mathutils import Quaternion, Vector


def parse():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--preview', action='store_true')
    opt = parser.parse_args(sys.argv[sys.argv.index('--') + 1:])
    if opt.image.suffix.lower() != '.png' or not opt.image.is_file():
        parser.error('需要一张已抠好的透明物品 PNG。')
    if opt.out.suffix.lower() != '.mp4' or opt.out.exists() or opt.out.is_symlink():
        parser.error('请指定未占用的 .mp4 输出路径。')
    return opt


def spawn(data, loc=(0, 0, 0)):
    obj = bpy.data.objects.new(data.name, data)
    scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_mode = 'QUATERNION'
    return obj


def material(name, rgb, roughness):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    node = mat.node_tree.nodes['Principled BSDF']
    node.inputs['Base Color'].default_value = (*rgb, 1)
    node.inputs['Roughness'].default_value = roughness
    return mat, node


def relief(path, resolution):
    image = bpy.data.images.load(str(path.resolve()))
    w, h = image.size
    rgba = np.empty(w*h*4, np.float32)
    image.pixels.foreach_get(rgba)
    rgba = rgba.reshape(h, w, 4)
    alpha = rgba[..., 3]
    yy, xx = np.nonzero(alpha > .5)
    if len(xx) < 64 or not np.any(alpha < .1):
        raise ValueError('没有清晰透明区域或主体为空，请重新抠出物品。')
    x0, y0 = xx.min(), yy.min()
    width, height = xx.max()-x0+1, yy.max()-y0+1
    size = max(width, height)
    scale = min(1.32/width, 1.82/height)
    # Occupied cells are connected into a front shell, a back and a rim.
    nx, ny = max(2, round(width*resolution/size)), max(2, round(height*resolution/size))
    xs = x0 + ((np.arange(nx)+.5)*width/nx).astype(int)
    ys = y0 + ((np.arange(ny)+.5)*height/ny).astype(int)
    mask = alpha[ys[:, None], xs] > .5
    j, i = np.nonzero(mask)
    if len(i) < 16:
        raise ValueError('主体过细，请使用轮廓较完整的物品图。')
    # Distance to the silhouette gives rounded depth, blurred to smooth ridges.
    dist = np.pad(mask.astype(float)*resolution, 1)
    for _ in range(resolution//2+1):
        dist[1:-1,1:-1] = np.minimum.reduce((dist[1:-1,1:-1], dist[2:,1:-1]+1,
            dist[:-2,1:-1]+1, dist[1:-1,2:]+1, dist[1:-1,:-2]+1))
    for _ in range(24):
        dist[1:-1,1:-1] = (dist[2:,1:-1]+dist[:-2,1:-1]+dist[1:-1,2:]+dist[1:-1,:-2])*.25
    dist = (dist[:-1,:-1]+dist[1:,1:]+dist[:-1,1:]+dist[1:,:-1])*.25
    grid = np.arange((nx+1)*(ny+1)).reshape(ny+1, nx+1)
    faces = np.stack((grid[j,i], grid[j,i+1], grid[j+1,i+1], grid[j+1,i]), axis=1)
    used, ids = np.unique(faces.ravel(), return_inverse=True)
    faces = ids.reshape(-1, 4)
    n = len(used)
    y, x = np.divmod(used, nx+1)
    xy = np.stack(((x/nx-.5)*width, (y/ny-.5)*height), axis=1)*scale
    # Sample only foreground texels, including at the rim.
    uv = np.stack(((xs[i]+.5)/w, (ys[j]+.5)/h), axis=1)
    coords = np.zeros((n, 2))
    for column in faces.T:
        coords[column] += uv
    coords /= np.bincount(faces.ravel())[:, None]
    a = np.pad(mask, 1)
    sides = []
    for k, near in enumerate((a[j,i+1], a[j+1,i+2], a[j+2,i+1], a[j+1,i])):
        sides.extend(faces[~near][:, [k,(k+1)%4]])
    l, r = np.array(sides).T
    for _ in range(4):
        smooth = xy.copy()
        smooth[l] += (xy[r]-xy[l])*.25
        smooth[r] += (xy[l]-xy[r])*.25
        xy = smooth
    q = dist[y, x]/max(1., dist.max())
    q[l] *= .35
    z = .026 + .235*np.sqrt(q*(2-q))*min(1, min(width,height)*scale)
    verts = np.vstack((np.column_stack((xy, z)), np.column_stack((xy, -z*.64))))
    polys = np.vstack((faces, n+faces[:, ::-1], np.stack((r,l,l+n,r+n), axis=1)))
    mesh = bpy.data.meshes.new('UV relief')
    mesh.from_pydata(verts.tolist(), [], polys.tolist())
    mesh.update()
    layer = mesh.uv_layers.new()
    layer.data.foreach_set('uv', coords[polys % n].astype(np.float32).ravel())
    front, node = material('Photo', (.6,.6,.6), .57)
    tex = front.node_tree.nodes.new('ShaderNodeTexImage')
    tex.image = image
    tex.extension = 'EXTEND'
    front.node_tree.links.new(tex.outputs['Color'], node.inputs['Base Color'])
    average = rgba[ys[j], xs[i], :3].mean(axis=0)
    edge, _ = material('Rounded edge', average*.72, .49)
    mesh.materials.append(front)
    mesh.materials.append(edge)
    for p in mesh.polygons:
        p.use_smooth = True
        p.material_index = int(p.index >= len(faces))
    return mesh, verts


def studio():
    scene.render.engine = 'CYCLES'
    prefs = bpy.context.preferences.addons['cycles'].preferences
    try:
        prefs.compute_device_type = 'OPTIX'
        prefs.get_devices()
        if any(d.type == 'OPTIX' for d in prefs.devices):
            for d in prefs.devices:
                d.use = d.type == 'OPTIX'
            scene.cycles.device = 'GPU'
            scene.cycles.denoiser = 'OPTIX'
    except (TypeError, RuntimeError):
        scene.cycles.device = 'CPU'
    scene.cycles.samples = 4 if opt.preview else 8
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 2
    scene.render.use_persistent_data = True
    scene.render.resolution_x, scene.render.resolution_y = (270,480) if opt.preview else (540,960)
    scene.render.resolution_percentage = 100
    scene.render.fps = 30
    scene.render.image_settings.file_format = 'FFMPEG'
    scene.render.ffmpeg.format = 'MPEG4'
    scene.render.ffmpeg.codec = 'H264'
    scene.render.ffmpeg.constant_rate_factor = 'HIGH'
    scene.render.ffmpeg.audio_codec = 'NONE'
    scene.view_settings.view_transform = 'Standard'
    scene.world = bpy.data.worlds.new('Warm sky')
    scene.world.color = (.46, .45, .44)
    cam = spawn(bpy.data.cameras.new('Wide lens'))
    cam.data.lens = 36*F
    cam.data.clip_start = .035
    scene.camera = cam
    for pos, power, size, color in [
        ((-3,4,.6), 185, 4, (1,.92,.83)),
        ((3,1,0), 95, 3, (.85,.94,1)),
        ((1,4,-6), 190, 3, (1,.91,.8))]:
        lamp = bpy.data.lights.new('Softbox', 'AREA')
        lamp.energy, lamp.shape, lamp.size, lamp.color = power, 'DISK', size, color
        light = spawn(lamp, pos)
        light.rotation_quaternion = (Vector((0,0,-3))-light.location).to_track_quat('-Z','Y')
    white, node = material('Warm white', (.86,.82,.78), 1.)
    node.inputs['Emission Color'].default_value = (.98,.94,.91,1)
    node.inputs['Emission Strength'].default_value = .32
    mesh = bpy.data.meshes.new('Studio')
    mesh.from_pydata([(-30,-30,0), (30,-30,0), (30,30,0), (-30,30,0)], [], [(0,1,2,3)])
    mesh.materials.append(white)
    spawn(mesh,(0,0,-12))
    # Radiused floor sweep keeps the intro free from a horizon line.
    sweep = bpy.data.meshes.new('Sweep')
    arc = [(0, 10)] + [(3-3*cos(pi*i/48), -8-3*sin(pi*i/48))
                        for i in range(25)] + [(30, -11)]
    sweep.from_pydata([(x,y,z) for y,z in arc for x in (-30,30)], [],
                      [(i,i+1,i+3,i+2) for i in range(0,2*len(arc)-2,2)])
    for p in sweep.polygons:
        p.use_smooth = True
    matte, bsdf = material('Sweep white', (.72,.69,.67), 1.)
    bsdf.inputs['Emission Color'].default_value = (.98,.94,.91,1)
    bsdf.inputs['Emission Strength'].default_value = .24
    sweep.materials.append(matte)
    return spawn(sweep)


def ease(t):
    return .5-.5*cos(pi*min(1, max(0,t)))


def place(obj, x, y, depth, roll, pitch, yaw):
    obj.location = ((x-.5)*depth*9/16/F, (.5-y)*depth/F, -depth)
    face = Vector((0,0,1)).rotation_difference(-obj.location.normalized())
    obj.rotation_quaternion = (face @ Quaternion((0,0,1), radians(roll)) @
        Quaternion((1,0,0), radians(pitch)) @ Quaternion((0,1,0), radians(yaw)))


CUTS = (94,116,141,170,198,225,254,281,310,338,360)


def animate(scene):
    frame = scene.frame_current-1
    t = frame/30
    wave = sin((frame-116)*2*pi/13.85)
    main = actors[0]
    if frame < 94:
        for obj in actors[1:]:
            obj.location = (0,0,20)
        jump = ease((frame-64)/9)-ease((frame-74)/10)
        back = ease((frame-78)/16)
        depth = 2.81-.43*ease(frame/54)-.23*jump+4.3*back
        place(main, .5, .526-.09*jump+.151*back, depth,
              8*sin(t*4.3)+2*wave, -12*cos(t*5)+14*jump, 21*sin(t*5-.8))
        low = (vertices @ np.array(main.rotation_quaternion.to_matrix()[1])).min()
        floor.location.y = main.location.y+low-.36*jump-.036*abs(wave)
        return
    floor.location.y = -50
    b = max(i for i, f in enumerate(CUTS) if f <= frame)
    k = frame-CUTS[b]
    f = ease((k-1)/13)
    start = 1-f
    x, y, d = .5, .50, 3.76-1.84*f
    roll, pitch, yaw = 3*wave, -8, 8*wave
    if b == 0:
        y = .68-.18*ease((k-15)/7)
        d = 6.68-1.0*ease(k/17)-3.66*ease((k-16)/6)
        pitch = -25*start
    elif b == 1:
        d = 2.02-.35*ease(k/4)
        pitch = 11*sin(k*.33)
    elif b == 2:
        x, y = .34+.16*f, .39+.1*f
        roll, yaw = -21*f+4*wave, 34-18*f
    elif b == 3:
        roll, yaw = 17*f, -77*start+8*wave
        x = .54-.09*sin(pi*f)
    elif b == 4:
        pitch = -46*f+4*wave
        y, d = .45+.05*f, 3.15-1.58*f
    elif b in (5,6):
        sign = -1 if b == 5 else 1
        yaw, roll = sign*(51-37*f), sign*(22*f+3*wave)
        x = .5+.064*sign
        d -= .20
    elif b == 7:
        pitch, yaw = -27*f, -17*f
        y, d = .49+.09*f, 3.45-1.81*f
    elif b == 8:
        roll, yaw = 18*f, 80-95*f
    else:
        rush = ease((k-1)/14)
        y, d = .67-.17*rush, 4.65-3.29*rush
        roll, pitch, yaw = -11+7*rush, 23*(1-rush), 14*(1-rush)
    if 0 < b < 9:
        fly = ease((k+CUTS[b]-CUTS[b+1]+5)/5)
        side = 1 if b in (1,4,7) else -1
        x += side*.76*fly
        d += .94*fly
        roll -= 36*side*fly
    place(main, x, y+.009*wave, d+.026*wave, roll, pitch, yaw)
    for m, obj in enumerate(actors[1:]):
        sx, sy = (-1,1,-1,1)[m], (-1,-1,1,1)[m]
        a = t*5+m*1.93
        pop = ease(k/(8+m)) if b == 0 else 1
        x = .5+sx*(.41+.047*sin(a)+.037*cos(m+b))*(.36+.64*pop)
        y = .5+sy*(.363+.052*cos(a*.83)+.033*sin(b+m))*(.31+.69*pop)
        roll = sx*(138 if sy < 0 else 34)+20*sin(a*.62)+90*(1-pop)
        d = 5.8+.79*cos(m*2+b)+.39*sin(a)+4.3*(1-pop)
        place(obj,x,y,d,roll,16*sin(a),32*cos(.67*a))


opt = parse()
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
F = .72
mesh, vertices = relief(opt.image, 132 if opt.preview else 230)
actors = [spawn(mesh) for _ in range(5)]
floor = studio()
scene.frame_start, scene.frame_end = 1, 360
bpy.app.handlers.frame_change_pre.append(animate)
opt.out.parent.mkdir(parents=True, exist_ok=True)
with tempfile.TemporaryDirectory(dir=opt.out.parent) as temp:
    scene.render.filepath = str(Path(temp).resolve()/'motion')
    bpy.ops.render.render(animation=True)
    movie, = Path(temp).glob('*.mp4')
    with movie.open('rb') as src, opt.out.open('xb') as dst:
        shutil.copyfileobj(src, dst)
print('Rendered', opt.out)
