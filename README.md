<div align="center">

![MeshSketch Studio](docs/hero.png)

![version](https://img.shields.io/badge/version-1.0.1-1F5F6B)
![python](https://img.shields.io/badge/python-3.11-3776AB)
![Qt](https://img.shields.io/badge/PySide6-6.6-41CD52)
![platform](https://img.shields.io/badge/platform-Windows-0078D6)
![tests](https://img.shields.io/badge/tests-185%20passing-brightgreen)
![offline](https://img.shields.io/badge/offline-no%20telemetry-555)

**简体中文** · [English](docs/USER_GUIDE_en.md)

</div>

---

**MeshSketch Studio** 是一个离线运行的二维网格与几何绘图工具，用来画科研示意图：
先规定 X、Y 方向各有多少个格子生成一张网格，再在网格上方画矩形、圆、多边形，
然后把和图形重叠的网格单元高亮出来，导出成能直接投稿的图。

![运行截图](docs/screenshot.png)

## 它解决什么问题

写论文画示意图时，网格和组件的位置要能精确对上、被组件盖住的网格单元要能单独标出来、
图要能按物理尺寸和 DPI 导出。这些事用通用绘图软件要么做不到，要么要靠手工对齐。

- **网格就是网格**。规定多少个格子就是多少个格子，画布上没有任何多余的参考线。
- **穿透选择**。完全不透明的图形盖在网格上时，仍然能直接点中它下面的节点、边、单元。
- **高亮是网格元素的事**。点格子高亮格子，点边高亮边，点顶点高亮顶点；
  格子被高亮时它的四条边和四个顶点一并高亮，不能单独取消。
- **图形专属高亮**。在图形上右键新建高亮组，它会自动把碰到的格子全部标出来，
  判定规则是"有任何接触就算"，图形一动就实时重算。
- **高亮可以分组管理**。每个组有名字、颜色和开关，随时禁用、启用、改色、删除。
- **出版级导出**。PNG / JPG / TIFF 带正确 DPI 和透明背景，PDF / SVG 是真正的矢量，
  CSV 分表导出节点、边、单元连接和图形，DXF 交换二维几何。

## 快速开始

需要 Windows 10/11、Python 3.11、PySide6 6.6 和 Pillow 10。

```bat
run.bat
```

`run.bat` 从 `.local\python-path.txt` 或环境变量 `MESHSKETCH_PYTHON` 读取解释器路径。
也可以直接：

```bat
"<你的 python 3.11>" launch.py
```

## 怎么用

| 想做的事 | 操作 |
| --- | --- |
| 生成网格 | 工具栏「新建网格」，在属性栏改 X 数量、Y 数量、格子边长 |
| 画图形 | 工具栏选「矩形」「圆」「折线」，在画布上拖 |
| 改样式 | 选中图形，在属性栏改边框颜色、粗细、线型、透明度和填充 |
| 高亮几个格子 | 树里右键「高亮组」→「新建高亮组」，然后在画布上点格子；再点一次取消 |
| 高亮图形盖住的格子 | 树里右键那个图形 →「新建高亮组」 |
| 临时关掉一组高亮 | 树里右键那个高亮组 →「禁用」；再点一次「启用」 |
| 导出 | 菜单「导出」，可分别选择是否显示网格、高亮、标注 |

## 测试

```bat
"<你的 python 3.11>" -m pytest -q
```

185 项测试，覆盖网格拓扑与正方形硬约束、几何数学、命中与穿透选择、撤销、
工程读写、导出尺寸与内容开关，以及按真实操作流程驱动的端到端用例。

## 代码结构

```
src/meshsketch_studio/
  core/       纯 Python 文档模型：网格、几何、图层、高亮、重叠计算、撤销
  canvas/     QGraphicsView 画布、渲染器、交互工具
  ui/         主窗口、停靠面板、对话框；主窗口按职责拆成 ui/window/ 下的五个模块
  services/   设置、国际化、持久化、导出、DXF
tests/        单元、GUI 与端到端流程测试
docs/         架构、决策、验收矩阵、测试报告、双语使用说明
```

## 数据与隐私

工程是 UTF-8 JSON 的 `.msketch` 文件。设置存在用户自己的应用数据目录里。
不联网、不写注册表、不上传任何东西。

## 许可

专有——许可由项目所有者决定。
