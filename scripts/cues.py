#!/usr/bin/env python3
"""Prepare short video-edit directions. No uploads, paid calls or fallback to text-to-video."""
import argparse
from pathlib import Path
import hashlib
import json

GUIDE = Path(__file__).resolve().parents[1] / "assets" / "motion.mp4"
MODES = {
    "human": "保留年龄、五官、头发服装。按人物身体结构用手和脚完成动作，不继承参考角色外形。",
    "pet": "保持照片中的物种、眼色、毛色花纹和真实体态。用原有肢体表演，猫狗用前爪和肉垫。不要人手、玩具或卡通化。",
    "object": "不长脸和四肢，用同一物品的侧缘和底面完成贴镜与遮镜，保持材质与轮廓。"
}
STAGES = {
    "A": "开场独处，急拉远后分身散开，结束时中心主角正向镜头扑来。",
    "B": "从贴镜开始，保留斜伸、回头、遮镜和甩镜过程，画边分身跟随原片。",
    "C": "从侧坐开始，保留托腮眨眼、贴地前伸、转身、上举和再次扑近，画边分身留到最后。",
    "full": "第一次扑近后继续保留画边分身，直到最后一帧。"
}


def prompt(kind, identity, part="full", bundled=True):
    if not identity.strip():
        raise ValueError("请写出图1中主角的特征。")
    source = "每只布偶猫" if bundled else "所有大小角色"
    stage = STAGES[part] if bundled or part != "full" else ""
    return (f"把视频1里的{source}都换成图片1中的同一个主体（{identity.strip().rstrip('。')}），"
            "包括远处、背面、倒置和画边只露出一部分的分身。外观只取自图片1。"
            "逐镜保留视频1的背景、动作、运镜、切点和原声。分身的数量、大小、位置和进出画时机逐镜跟随视频1。"
            + stage + MODES[kind] + "全屏无黑圈、无字幕。")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kind", choices=MODES, required=True)
    p.add_argument("--identity", required=True)
    p.add_argument("--part", choices=STAGES, default="full")
    p.add_argument("--guide", choices=["video"], default="video")
    p.add_argument("--file", type=Path, help="本次明确选用的视频或所选分段的实际文件")
    p.add_argument("--inspect", action="store_true", help="显示需要导入的文件信息和短指令")
    args = p.parse_args()
    if args.part != "full" and not args.file:
        p.error("分段时请用 --file 指定对应的参考短片。")
    path = args.file or GUIDE
    if not path.is_file() or path.stat().st_size < 1024:
        p.error("缺少有效的参考视频，请停止生成并重新导入。")
    with path.open("rb") as stream:
        if b"ftyp" not in stream.read(64):
            p.error("这不是可识别的 MP4 参考文件。")
    try:
        text = prompt(args.kind, args.identity, args.part, bundled=path.resolve() == GUIDE)
    except ValueError as exc:
        p.error(str(exc))
    if args.inspect:
        print(json.dumps(dict(status="needs_media_binding", video_file=path.name,
            bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            prompt=text), ensure_ascii=False))
    else:
        print(text)
