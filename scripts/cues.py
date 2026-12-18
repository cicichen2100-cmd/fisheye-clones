#!/usr/bin/env python3
"""按本次照片和实际可用的生成时长，输出单条或单段模型提示。"""
import argparse
import math

# Each interval begins with the pull-back or cut. The last pose lands inside it.
CUTS = (0, 54, 81, 94, 116, 141, 170, 198, 225, 254, 281, 310, 338, 360)
PARTS = {"full": (0, 13), "A": (0, 4), "B": (4, 8), "C": (8, 13)}
ACTIONS = {
    "human": (
        "保持年龄、五官、发型、衣着鞋袜与配饰，身体比例真实。动作符合年龄，靠运镜实现腾空感。",
        "独自蹲坐，手垂在膝前，低头听到声音，抬眼，歪头眨眼笑",
        "两手下探，身体轻弹起又俯下，衣摆跟着落稳",
        "双手撑低看地面", "抬头",
        "正面迎镜，两手从下方伸向镜头两侧，张嘴笑，手近脸远",
        "拉开，斜身左右手一高一低，张开掌心够镜头",
        "背侧蹲坐，肩先动，扭头回望，脸突然靠近",
        "切地面仰拍，向前迈一步，鞋底或原有袜底贴近镜头再移开",
        "坐下，单手轻托腮，嘟嘴靠近，两眼看镜头",
        "换到另一侧斜倚，以手托脸，俏皮眨一只眼，短暂吐舌",
        "俯身一手撑地，另一掌沿地面从画面底部探到镜前",
        "切背面，转身仰头，手在脸侧挥一下，送飞吻",
        "从俯拍远景急推，仰脸笑着伸出双手抓住镜头两边，保留眼睛"
    ),
    "pet": (
        "保留物种、体态、眼色、耳尾、花纹及原有配饰。依原有关节运动，不长人手人脚。无爪动物用吻端、翼尖或身体侧缘替代。",
        "独自伏低，抬眼闻声，歪头眨眼，耳朵轻动",
        "前身压低后轻弹再落稳，毛发跟随惯性",
        "前身压低", "猛抬眼",
        "镜头冲向正脸，前爪从两侧探来，鼻尖靠近",
        "拉开，斜着身子一高一低地拨镜头",
        "从背侧迅速回头，耳朵、胡须随动，鼻尖冲近",
        "切极低机位，近侧肉垫一步迈到镜头前再移开",
        "蹲坐，前爪在脸颊旁蹭一下，歪头直视",
        "斜卧换边，轻眯一只眼，舌尖一闪",
        "伏低，单爪沿地面探到画面下沿，肉垫放大",
        "转背再扭头，抬爪挠空气",
        "俯拍急推，两前爪朝镜头两侧探出，鼻尖和眼睛迫近停住"
    ),
    "object": (
        "保持外形、材质、正反朝向和已有图纹，刚体运动，轮廓不融化，不长五官或肢体。未见背面只做小角度转向。",
        "单件落在地面，略低头再回正，随短音停顿两次",
        "重心下沉，轻轻弹起，落地回弹",
        "停稳", "转向正面",
        "正面骤然靠近，近边缘放大，关键图案保持清晰",
        "退远再斜着靠近，左右边角一高一低",
        "从侧面转回正面，亮面掠过镜头",
        "低机位，底缘先靠近再滑开",
        "向一侧倾斜，贴近停一拍",
        "换边俏皮地摆一下，用反光带出材质",
        "贴地向前，前缘从画面下沿抢入前景",
        "绕竖轴摆转，侧缘划弧回正",
        "从远处迎面冲近，正面标志清楚，满幅刹停"
    )
}

def seconds(frames):
    return f"{frames:.2f}".rstrip("0").rstrip(".")


def prompt(kind, identity, part="full", duration=None, guide="none"):
    lo, hi = PARTS[part]
    start, end = CUTS[lo], CUTS[hi]
    duration = duration if duration is not None else (end - start) / 30
    if not math.isfinite(duration) or duration <= 0 or not identity.strip():
        raise ValueError("请给出有效时长和主体特征。")
    def stamp(frame):
        return seconds(duration * (frame - start) / (end - start))
    style, a, b, c, d, *beats = ACTIONS[kind]
    line = [f"{seconds(duration)}秒，9:16竖屏，全画幅超广角。图1唯一原型为{identity.strip()}。主角居中，所有迷你分身都与主角外观和细节完全一致。{style}"]
    if guide != "none":
        line.append("视频1只提供节奏、运镜、构图和动作方向。画面内所有大小角色全部换成图1主体，包括倒置、半出框、背身和远处的副本。仅保留图1已有属性，按图1结构重新表演。")
    line.append("无缝暖白摄影棚，柔顶光、接触软影，保留图1质感。近大远小，镜头急推急拉，脸或标志不拉伸。")
    if part in ("B", "C"):
        line.append("第一帧已有中心主角与边缘四个小分身，倒着或侧着入画，错开动作，主角始终最大。")
    actions = [a, b, f"{c}，镜头突然升高拉远，单个主体缩到下方约画高两成",
               f"这时才弹出四个小分身，向四角散开，上方侧倒、下方探入。中央主体{d}，蓄势靠近"] + beats
    for i in range(lo, hi):
        tail = f"，{stamp(352)}秒落定并保持到结束" if i == 12 else ""
        line.append(f"{stamp(CUTS[i])}–{stamp(CUTS[i+1])}秒，{actions[i]}{tail}。")
    if part != "A":
        scope = f"从{stamp(116)}秒起" if part == "full" else "本段"
        line.append(f"{scope}每次换姿先拉开再冲近，峰值稍停，边缘分身独立摇摆不挡主角。硬切换姿。")
    line.append("无多余角色、拼格、黑色圆框、字幕或旁白。")
    return "\n".join(line)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--kind", choices=ACTIONS, required=True)
    p.add_argument("--identity", required=True)
    p.add_argument("--part", choices=PARTS, default="full")
    p.add_argument("--seconds", type=float)
    p.add_argument("--guide", choices=("none", "video"), default="none")
    args = p.parse_args()
    try:
        print(prompt(args.kind, args.identity, args.part, args.seconds, args.guide))
    except ValueError as e:
        p.error(str(e))
