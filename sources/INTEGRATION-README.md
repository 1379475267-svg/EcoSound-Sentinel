# 声境哨兵：BirdBox + BirdNET 本地整合预览

2026-10-20。属于既有声境哨兵项目的独立集成模块，尚未并入正式工作台或部署上线。

## 启动

在本目录运行 `powershell -ExecutionPolicy Bypass -File .\start.ps1`，浏览器打开 http://127.0.0.1:8767 。
使用现有 `Downloads/BirdBox/.venv`；不需要新装模型。界面支持上传 MP3/WAV/FLAC/OGG，最长 10 分钟、最大 200 MB；也可运行 BirdBox 仓库自带的 15 秒示例。
MP3 使用随包 soundfile/libsndfile 解码为 float32 WAV 后交给两个引擎，保留采样率、声道和解码样本，不做增益调整或重采样。每次运行同时保留 original.mp3、input.wav、各自 SHA-256 和解码元数据；WAV/FLAC/OGG 仍按原字节复制。
启动器单独从 `.web-deps` 加载 Starlette 1.7.0（首次缺失时通过 pip 安装）。本机 Streamlit 1.58.0 与 Starlette 1.9.0 的媒体压缩中间件不兼容，导致图片/音频响应错误；局部固定版本不修改 BirdBox 原环境。
上传和分析不会自动播放音频。试听仅在点击播放器后进行。

默认 BirdBox 位于用户 Downloads/BirdBox，模型为 models/Just-Bird.pt；
BirdNET 使用 C:\Program Files (x86)\BirdNET-Analyzer\BirdNET-Analyzer.exe。
可通过 ECOSOUND_BIRDBOX 和 ECOSOUND_BIRDNET 环境变量调整。

## 流程与语义

1. 将输入复制到独立 runs/时间-随机ID/input 文件，记录原名、音频参数与 SHA-256。
2. 两套官方程序在各自现有运行环境中分别分析完整输入；记录命令、耗时、输出、日志和关键文件哈希。
3. BirdBox 读取 with_algorithm_metadata.json 的完整精度时间；简化 CSV 仅作原始附件，因其时间四舍五入到 0.1 秒。
4. BirdNET 读取本录音的 *.BirdNET.results.csv；保留全部原始类别，不通过旧 taxonomy membership 宣称完整鸟类分类。
5. 采用严格大于零的时间重叠建立多对多关联，时间边界仅相接不关联；保留所有单侧事件。不同引擎分数保持独立。
6. 尾部填充窗口保留 raw_end，展示结束时间截到实际音频长度。
7. 人工备注由用户提交，追加写入本次运行的 review_notes.jsonl；不构造真实用户研究数据，不自动成为物种真值。

时间重叠不证明同一声源、物种正确或“两个模型一致”。同一 BirdNET 窗口可能包含多个鸟声和多个物种；BirdBox 单类别模型也可能漏检、误检。
当前没有 BirdBox 门控裁剪、分数融合、模型训练或四川专用模型。不能宣称声学准确率或人工效率提高。
展示频谱包括 BirdBox PCEN、BirdNET V2.4 模型内部特征和原始音频 STFT。三者的处理方式不同，应按各自视图解释，不能把通用 STFT 当作任一模型的输入。

## 结果与隔离

每次运行单独保存 input、birdbox/、birdnet/、aligned.json、events.csv、manifest.json，以及用户实际提交时才产生的 review_notes.jsonl。
读取历史运行时校验原始输入与分析输出的 SHA-256。备注为后续追加数据，不包含在初始分析哈希清单；这不是防篡改签名机制。
任一引擎失败时保存失败清单和日志，不显示为完整联合结果。单个引擎限时 30 分钟。
本模块不导入 ecosound.store，不访问生产 SQLite，不写入历史实验或参赛材料。原始 BirdBox 安装和 BirdNET 安装保持原样。

## 验证

运行 `python -m unittest -v test_pipeline.py` 验证对齐边界、多对多、空结果、非法数值、尾窗、来源冲突和文件篡改发现。
实际模型联调请使用 `python pipeline.py <音频路径>`；结果仅证明调用和对齐流程可用，不能用无独立标签的示例计算识别准确率。

## 第三方来源

- BirdBox: https://github.com/birdnet-team/BirdBox 。当前本机 LICENSE 为 AGPL-3.0；采用官方 Just-Bird.pt。
- BirdNET-Analyzer: https://github.com/birdnet-team/BirdNET-Analyzer 。使用既有安装及 V2.4 模型。

代码和模型许可应分别按实际发布版本核对；本模块未重新分发第三方代码或模型，公开打包时需保留对应许可和来源说明。

## 2026-10-20 PCEN 显示补充
统计数字下方新增 BirdBox PCEN 频谱。直接调用本机 BirdBox 的 compute_pcen_for_inference 和 render_spectrogram_image，使用官方 inferno / 0–100 渲染设置；从原始输入重新生成，不是原推理时留存的中间图。可切换全部重叠 3 秒窗，默认定位最高分事件附近。检测框来自合并后的事件，按官方 HTK Mel 频率坐标映射，不能视为该窗的原始 YOLO 框。频谱计算有内存缓存，不改写历史分析结果。

## 2026-10-22 三类频谱对照

结果页提供“频谱对照”“BirdBox”“BirdNET”“原始频谱”视图。BirdBox 显示官方 PCEN 特征；BirdNET 显示随包 V2.4 TFLite 模型中 MEL_SPEC1 与 MEL_SPEC2 两路中间特征；原始频谱显示对输入音频另行计算的 STFT。BirdNET 特征通过原模型和随包 TensorFlow Lite 解释器重新计算，只为可视化，不参与结果预测或更改历史记录。

三类图共享所选 BirdBox 时间窗的秒级坐标。BirdNET 的内部窗口按其三秒窗口边界显示，因此选定时间窗可能与一个或多个 BirdNET 窗口相交。不同特征的频率刻度和颜色范围不同，热图颜色不能直接作跨模型强度比较。该版本要纳入便携发布包时，需重新生成版本并单独验证 BirdNET 中间张量读取和前端渲染；旧包的验证不覆盖此项。


## 中文名称
界面优先使用本机 BirdNET V2.4 中文标签，缺失时使用声境哨兵本地中文显示表；按学名精确关联。无有效中文译名时显示原英文，不把占位文字当译名。BirdBox 的 bird 显示为疑似鸟声，不附加物种推断。候选表、关联表和候选选择框均已接入。中文仅用于显示，原始预测、学名与导出证据保持原样。


## Windows 本机启动版（2026-10-21）
入口为 dist/声境哨兵-本机版/声境哨兵.exe，桌面快捷方式为声境哨兵-双引擎版。通过 desktop/build.ps1 可重新编译。复用已有 Python/BirdBox/BirdNET，本包不能直接转移到未安装依赖的电脑。启动专用本机端口 8768，默认用 Edge 应用窗口打开；关闭控制窗口释放专属 Windows Job 中的服务进程。
验证：EXE --check 退出码0；--smoke-test 退出码0，实际启动服务得到健康检查 HTTP200，停止后8768无监听；原8767预览仍返回HTTP200。未运行新的声学推理、未播放录音。


## 独立离线包（2026-10-21）
发布包：D:\EcoSound-Releases\EcoSoundSentinel-Windows-x64-20261021.zip，1320592906 字节，解压约4.08GB，49299个文件，ZIP CRC全量检查通过。包含相对路径配置、包内Python、BirdBox和BirdNET模型与运行库、源码及许可。不含用户录音、生产数据库或审核记录。
隔离验证记录：D:\EcoSound-Releases\validation-20261021\validation.json；包内导入、6项逻辑测试、官方15秒音频真实推理、前端组件、EXE服务启动退出均通过。换英文空格路径、移除原Python PATH和用户site后测试成功；未在另一物理电脑/干净VM测试。
重要兼容限制：BirdNET原运行库不兼容中文安装路径；启动器已加提示。请完整解压到英文路径，例如D:\EcoSoundSentinel。Python、模型均无需另行安装；Windows .NET4.x与浏览器仍属于系统前提。


## 精简中文版（2026-10-21）
发布包：D:\EcoSound-Releases\EcoSoundSentinel-Windows-x64-20261021-slim-zh.zip，909554624字节；解压2699228226字节；20852个文件。相对旧版压缩包缩小约31%，解压体积缩小约34%。保留实际使用的两个模型和物种中文映射，按推理用途裁剪静态编译库、训练/导出依赖、测试资料、重复SavedModel格式及旧Gradio界面资源。
中文覆盖上传控件、表格工具栏、坐标轴、片段编号、界面状态与参数摘要。框架私有副本位于.web-deps/streamlit，原BirdBox安装保持原样；中文资源重命名防缓存。原始科研字段与无可靠译名的名称保留原文。
隔离验证：D:\EcoSound-Releases\validation-slim-20261021\validation.json。包内导入、6项逻辑测试、双引擎示例3/4/3、前端组件、EXE启动退出和浏览器中文界面检查通过；ZIP全量CRC通过。仍要求英文安装路径；尚未跨机器实测。新版端口8770。旧版发布包保留。

