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
    "A": "先单独出镜，突然拉远，再分散至画边，主角抬头。此段不提前扑近。",
    "B": "沿用起始的边缘分身，依次正扑、斜伸、背身回头和低机位遮镜。每次换景都保留画边分身。",
    "C": "沿用起始的边缘分身，依次托腮、换边、从下沿伸来、转身挥动、扑近。分身一直留到最后。",
    "full": "先独处，拉远后分身飞到四周。此后每个镜头都保留边角分身，逐次照做正扑、斜伸、背身回头、低机位遮镜、两次托腮、贴地前伸、转身挥动、最后扑近。"
}


def prompt(kind, identity, part="full"):
    if not identity.strip():
        raise ValueError("请写出图1中主角的特征。")
    return ("把视频1里所有大小角色都替换为图片1里同一个" + identity.strip().rstrip("。") +
            "，包括边缘只露半身、倒置、背面和远处的分身。只替换主体，跟随视频1的动作、机位、前后距离、切点和节奏。"
            + STAGES[part] + MODES[kind] + "暖白满屏，无黑圈、字幕或旁白。")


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
        text = prompt(args.kind, args.identity, args.part)
    except ValueError as exc:
        p.error(str(exc))
    if args.inspect:
        print(json.dumps(dict(status="needs_media_binding", video_file=path.name,
            bytes=path.stat().st_size, sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
            prompt=text), ensure_ascii=False))
    else:
        print(text)
