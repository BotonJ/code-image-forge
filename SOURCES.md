# 来源

每个来源给了本技能什么。链接为原始出处；引文见 `references/concepts.md`。
原始语料（PDF 解析结果、网页存档）在上级目录 `代码绘图/`，不随技能分发。

## 一手文章

| 来源 | 链接 | 贡献 |
|---|---|---|
| Richard Sutton, *The Bitter Lesson*（2019-03-13） | http://www.incompleteideas.net/IncIdeas/BitterLesson.html | 搜索与学习；规则表只是启动先验 |
| Yoko Li / a16z, *The Next Frontier of Visual AI Is Code*（2026-06-02） | https://a16z.com/the-next-frontier-of-visual-ai-is-code/ | 代码原生 vs 像素原生；Code → Render → Inspect → Revise；模型 + 表示 + 渲染器；观察工具与记忆；与生成器一起写测试 |
| Yoko Li / a16z, *Knowing When to Stop: The Art of Making a Loop Converge*（2026-08-06） | https://a16z.com/knowing-when-to-stop-the-art-of-making-a-loop-converge/ | 收敛的四个条件；验证器定义进步；回报递减；停止规则来自生成器之外 |
| Simon Willison, *Code-driven AI illustrations are more useful than images from dedicated image models*（2026-11-28） | https://simonwillison.net/2026/Nov/28/code-driven-ai-illustrations/ | 实操实录：不渲染看不见错误；"指哪"式反馈；可编辑性 |
| *The Last Boring Slide*（单文件 WebGL 演讲） | 制品页（Artifact） | 存在性证明；"清单 + 生成函数 + 引擎"的制品结构；画布上的出处纪律 |

*The Last Boring Slide* 是一个约 5 MB 的单文件应用（内联 Three.js），正文由脚本在画布上现画，静态抽取只能得到标题。
本技能对它的理解来自解析其内联脚本中的场景表与演讲备注。

## Kolmogorov 复杂度 与 低复杂度艺术

| 来源 | 链接 | 贡献 |
|---|---|---|
| Jürgen Schmidhuber, *Low-Complexity Art*（Leonardo 30:2, 1997；网页版 24 节） | https://people.idsia.ch/~juergen/locoart/locoart.html | 两个相互冲突的目标；"可接受但简单"更难；编码方案与好风格的准则；圆文法 Rule 1–6；算法工坊 || Schmidhuber, *Basic Concepts of Kolmogorov Complexity* | https://people.idsia.ch/~juergen/kolmogorov.html | K 的定义、不变性、不可计算 |
| *Kolmogorov complexity*（Wikipedia） | https://en.wikipedia.org/wiki/Kolmogorov_complexity | 曼德博集合例；压缩体积是 K 的上界；条件复杂度与互信息 |
| *Algorithmic information theory*（Scholarpedia） | http://www.scholarpedia.org/article/Algorithmic_information_theory | MDL；通用搜索与时间有界复杂度；实用近似的告诫；归一化压缩距离 |
| Ladha, *CS 4510 Lecture 16: Kolmogorov Complexity*（Georgia Tech） | 课程讲义 | 大多数串不可压缩；"有用的图像充满模式" |
| KTH DD2440 *lecture14* | 课程讲义 | 通用压缩器的下界；压缩器与 K 的差异 |

注意：网页版论文共 24 节。概念对照里引用的"主观性"（第 4 节）、"按圆编号编码"（第 11 节）、
"美与最小描述长度"（第 13–16 节）、"创作之难"（第 18 节）、"展望"（第 20 节）在旧版语料中缺失，重写时补读。

## 程序化生成

| 来源 | 链接 | 贡献 |
|---|---|---|
| Shaker, Togelius, Nelson, *Procedural Content Generation in Games*（2016，开放获取） | https://pcgbook.com/ | 方法分类；第 4 章的噪声、fBm、可控性评价 |
| Shaker / Togelius / Nelson, *Procedural Content Generation*（ITU 2013，11 讲） | http://pcg.wikidot.com/ | 五个问题；生成后测试；表示谱系；评估三分法；表达力分析；混合主动；适应度之难 |
| Red Blob Games, *Noise* | https://www.redblobgames.com/articles/noise/ | 噪声的频率、振幅、倍频；可平铺噪声；噪声的颜色 |
| *Procedural generation*（Wikipedia） | https://en.wikipedia.org/wiki/Procedural_generation | 参数有限导致重复；procedural oatmeal；种子只在特定算法下有意义 |

## 没有采用为来源的

- 旧版技能曾引用 Coda-DaVinci 项目页（视频生成）。它讲的是三维场景与视频，与静态图素材关系较远，重写后不再作为依据。
- WCAG 对比度标准（正文 4.5:1、大字 3:1）作为工程默认值使用，不来自上述任何来源。
