# 绑定与验收

## 导入两份真实素材

1. 在当前会话中取得用户照片的图片引用。能读取技能资源时找到 `assets/motion.mp4`，用宿主实际提供的素材导入能力把它转成视频输入。不要只把参考视频给看图模型分析。若有单独的编辑源视频槽，把视频放在此处，外观参考图放在图片槽。
2. 只有沙箱路径时，按需用 `sandbox_upload_skills` 放入完整包。可用 `sandbox_download_files` 时仅通过 `file_paths` 私下取回参考，不填写 `publish_file_paths`。看返回值是否能作为本次视频模型的输入；仍是文件路径时还需要媒体导入。只使用实际可用的工具，不编造素材 ID、下载链接或参数。
3. 点击或提交生成前，确认输入列表里同时有图片和可播放的参考视频。能预览时检查视频前段独处、中段回头、末段双侧靠近。模型仅支持首帧、仅返回文字或拿不到视频引用时，告诉用户「当前入口没有接收到动作视频，本次没有提交生成。请在支持视频参考的入口同时放入照片和动作片，选择视频编辑或全能参考。」不得用消息中的效果录屏顶替。

可选的本地检查使用 Python 3.9 以上，以下示例从技能目录运行。

```bash
python3 scripts/cues.py --kind pet --identity "蓝眼睛、深耳尖、白胸口的布偶猫" --inspect
```

人物用 `human`，宠物用 `pet`，物品用 `object`。检查通过仅返回 `needs_media_binding`，表示本地文件存在，仍需导入模型。只将 `prompt` 内容和实际素材一并提交。也可省略 `--inspect` 直接输出提示词。

## 只在必要时分段修复

整片不合格时先说明丢了哪一段，特别检查分身是否在第一次扑近后全部消失。视频确已绑定但节拍偏离、用户同意分段且宿主能编辑短视频时，用下表分别裁出**参考视频**的三段。每段都要独立绑定同一张用户照片与对应视频片段。现成的合格片段可保留。不要拿上一段的尾帧重新设计后续动作。

| 段 | 源视频帧，30 fps，左闭右开 | 保留的场面 |
| --- | --- | --- |
| A | 0–116 | 开场到四周分身出现 |
| B | 116–225 | 迎镜、对角伸、回头、低机位遮挡 |
| C | 225–360 | 两次托腮、贴地、转身、扑近 |

例如 C 段用 `python3 scripts/cues.py --kind pet --identity "蓝眼布偶猫" --part C --file ref-C.mp4` 获取提示。只支持单图或不能绑定片段时不消耗次数。

## 合片或配乐

用户要沿用原生声音且整片已合格时直接交付。需要合片、替换音轨或抽取验收图时再用 FFmpeg，按环境变量 `FFMPEG`、系统命令和已安装的 `imageio_ffmpeg` 顺序查找。示例按一条完整片或三段选其一。

```bash
python3 scripts/finish.py full.mp4 --out edited.mp4 --review frames.jpg
python3 scripts/finish.py A.mp4 B.mp4 C.mp4 --out joined.mp4 --review cuts.jpg
```

输出文件名需未占用。输入视频接近 9:16，允许 1.5% 的比例差。默认用包内原创 `assets/beat.m4a` 覆盖生成的声音，不叠加。也可用 `--audio` 指定获准使用的 12 秒以上音频或带声视频，或用 `--mute` 静音。合成结果为 720×1280、30 fps、360 帧的 H.264 视频。命令成功只表示完成封装，需进一步播放和查验。

## 用户明确要求的物品浮雕版

只在用户明确要物品浮雕时用。用宿主抠出单个物品，输出彩色透明 PNG。Blender 4.3 根据轮廓估算厚度，背面为近似单色，无法还原照片外的细节。只适合不透明商品和玩具，不用于人物、宠物或常规视频换主体。

```bash
blender -b --factory-startup --python-exit-code 1 --python scripts/object_motion.py -- subject.png silent.mp4
python3 scripts/finish.py silent.mp4 --out object.mp4 --review object.jpg
```

