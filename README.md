# 声境哨兵 EcoSound Sentinel

声境哨兵是鸟声分析与人工核查工作台。它并行调用 BirdBox 和 BirdNET：前者标出疑似鸟声的时间及频率范围，后者提供可能的鸟种候选。工作台按时间关联结果，提供频谱查看、音频回听、中文鸟名展示、备注与结果导出。

## 当前版本

本仓库整理自 Windows x64「20261022 简体中文 MP3 与频谱展示版」。它支持 MP3、WAV、FLAC 和 OGG，并展示 BirdBox PCEN、BirdNET 模型中间特征及原始 STFT 频谱。模型输出是供人工核查的候选；时间重叠不代表物种或声源已被确认。

## 内容与运行

`app/` 包含工作台源码；`sources/` 包含启动器和历史打包、中文化脚本；`licenses/` 包含来源与许可信息；`settings.json` 描述便携版相对目录配置。

此仓库仅包含集成源码与许可资料，不包含 Python 运行环境、第三方程序、模型权重或可执行程序，因此下载本仓库**不能直接双击运行**。历史打包脚本依赖本地已有基础包，并不是通用的一键构建方案。完整 Windows 便携版可在本仓库的 Releases 中下载；也可按照相应项目官方文档自行准备兼容依赖并核对许可。

便携版要求 Windows x64，并需保留 `app/`、`runtime/`、`engines/` 等完整目录。由于原 BirdNET 运行库对中文路径存在兼容性限制，建议将程序解压到英文路径。该版本预设本地端口为 `127.0.0.1:8772`。运行环境和实际可用性应在目标电脑验证。

## 说明与许可

- BirdBox 及 Just-Bird 模型：https://github.com/birdnet-team/BirdBox
- BirdNET-Analyzer 与 BirdNET 模型：https://github.com/birdnet-team/BirdNET-Analyzer
- 本版本随包许可材料见 `licenses/` 和 `LICENSE-AGPL-3.0.txt`。BirdNET 模型使用受到非商业许可限制；具体使用、分发与二次开发应核对所用版本的完整许可和依赖条款。
- `sources/INTEGRATION-README.md` 及构建脚本为历史记录，可能包含旧端口或本机路径，请以当前配置与实际软件为准。
- 本仓库不包含运行中产生的录音、复核记录或历史分析结果。

当前项目不宣称双引擎提高识别准确率，模型结果需要结合原始录音和可靠参考信息核查。
