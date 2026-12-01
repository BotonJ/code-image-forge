# 概念对照：五个来源，每条落在哪

本技能的每条设计都能回到下面某个概念。想知道"为什么这样设计"看这里；执行任务时**不需要**读它。
来源链接见 `SOURCES.md`。引文为原文短句；括号里是它在技能里的落点。

---

## 一、Bitter Lesson（Richard Sutton，2019）

| 原文概念 | 原文 | 落点 |
|---|---|---|
| 利用算力的通用方法最终最有效 | "general methods that leverage computation are ultimately the most effective" | 技能的主线是闭环，不是规则表（SKILL §4） |
| 随算力扩展的两类方法：搜索与学习 | "The two methods that seem to scale arbitrarily in this way are search and learning." | **搜索**：一轮多个候选、变体间成对比较、保留最佳（loop §2.4、§3）。**学习**：已验证的生成器与令牌沉淀为 `examples/` 模板；`forge_state.json` 记录什么有效 |
| 内置人类知识短期有效、长期封顶 | "in the long run it plateaus and even inhibits further progress" | 硬约束表定位为"启动先验，可改"，不扩编（SKILL §7） |
| 只内置能发现复杂性的元方法 | "we should build in only the meta-methods that can find and capture this arbitrary complexity" | 模板只给结构，不给风格：令牌由色相生成，骨架由种子选，鼓励换参数而不是照抄 |
| 发现过程交给方法，不交给设计者 | "the search for them should be by our methods, not by us" | 纪律（轮次、回滚、停止）放进 `forge.py`，不放进提示词 |

## 二、The Next Frontier of Visual AI Is Code（Yoko Li / a16z，2026）

| 原文概念 | 原文 | 落点 |
|---|---|---|
| 两种栈：像素原生 / 代码原生 | "pixel-native generation … code-native generation" | 路由表（SKILL §0） |
| 模型产出的是生成像素的程序 | "it produces the program that produces the pixels" | 整个技能的前提：写生成器，不写图 |
| 产出是可继续用的制品，不是一次性的输出 | "it can be edited, reused, improved, versioned … validated against constraints" | 交付 `gen.py` + `spec.json` + SVG；`check` 即"按约束验证" |
| 闭环四步 | "Code → Render → Inspect → Revise" | SKILL §4 每轮四步 |
| 像素重试是新抽一次，代码重试是改进同一制品 | "each retry can improve the source artifact itself" | 补丁协议：改生成器，保留 `best/`，可回滚（loop §3） |
| 奖励说得出好坏，落不到具体修改 | "cannot map feedback cleanly onto a specific source-level edit" | 每条问题带元素 id；`view --ids`、`table --at` 把位置对到元素 |
| 三件套：模型 + 符号表示 + 渲染器 | "Coding model + symbolic representation + renderer or engine" | 生成器与令牌（表示）、`forge render`（渲染器）；表示法是被设计的对象（representation.md） |
| 表示要对模型友好（OmniLottie） | "a compact sequence of commands and parameters that a model can generate" | `recipes` 的短函数；`CONFIG` 放在生成器顶部；绝对坐标 |
| 视觉程序的可验证闭环 | "debugging a visual program in a closed-loop, verifiable environment" | `forge.py` 的确定性校验：同输入同结论 |
| 渲染器成为反馈环境 | "renderers become feedback environments" | 渲染、测量、碰撞、图层隔离都拿浏览器当反馈环境 |
| 观察与修改的语义工具 + 记忆（VIGA） | "semantic tools for observation and modification, plus memory over prior attempts" | 观察：`view` `table` `isolate` `collide`；修改：改令牌；记忆：`log` `snapshot` |
| 写程序时同时写测试（Articraft3D） | "writing programs that define parts, geometry, joints, and tests" | `spec.assert` 与生成器一起写 |
| 产出得表现得像它所代表的东西 | "It has to behave like the thing it represents." | `spec.use`：使用尺寸、无缝、灰度；`E_TINY_AT_USE`、`tiletest` |
| 混合是未来 | "Pixel-native models will still be best for realism … Code-native systems will be better for structure" | 路由表的混合行；参考图作为目标状态 |
| 结构、渲染、反馈里的小错会跨轮复合 | "Small errors in structure, rendering, or feedback can compound quickly across iterations." | 浏览器实测优先；静态解析如实报告看不见的构造（`W_UNSEEN`） |
| 未解：审美有多少能被约束捕捉 | "how much of visual taste can be captured by constraints, tests, and feedback loops?" | 技能只承诺"不出错 + 结构清楚 + 可改"，审美交给评审者 |

## 三、Knowing When to Stop（Yoko Li / a16z，2026，上文的姊妹篇）

| 原文概念 | 原文 | 落点 |
|---|---|---|
| "做完了"是围绕作品的系统给出的判断 | "completion comes from outside the work itself" | 停止规则来自生成器之外（loop §4） |
| 模型总能再来一版，注意不到后几版只是不同 | "the last three revisions made the result different but not necessarily better" | `log` + `status`；"连续 2 轮无保留即停" |
| 循环的好坏取决于每一步的验证器 | "the loop is only as good as the verifier at each step" | 评审者不等于生成者；`check` 不打总分；`brief` 只给事实 |
| 验证器定义了什么是进步 | "It also defines what the loop treats as progress." | 问题清单（带数值与位置）而非布尔；侧写给评审 |
| 循环可能收敛到验证器而不是用户意图 | "The loop converged, but just on the verifier, not the user's intent." | `spec` 写目标状态；`forbid` 交给评审者 |
| 每一轮都要缩小当前与目标状态的差距 | "making each cycle reduce the distance between the current state and a desired state" | 一轮只改一类；`stats --diff` 确认落点 |
| 收敛的四个条件 | "A target state … An observable current state … A precise way to make changes … A stopping rule" | `spec.json` / 渲染图 + 几何 / 改令牌 / `status`（loop.md 开头的表） |
| 只看渲染结果常常不够，还要看底层结构 | "A rendered output alone is often not enough." | 看图的路径也配 `--ids` / `table` |
| 修改越局部，越能保住已经对了的部分 | "The more local the edit, the more likely the loop is to preserve what already works." | 补丁协议 |
| 可编辑 × 可验证：换一种表示，任务就挪到能收敛的象限 | "re-representing the task until it sits in the quadrant where loops converge" | 路由：有参考图、尺寸、约束的才进闭环 |
| 回报是对数的，过了平台期边际迭代会变负 | "More cycles do not just stop helping. They start hurting." | 默认 4 轮预算；保留最佳；回滚 |
| 成本要可见：每轮花多少、换来多少进步 | "cost per iteration, progress per dollar" | `log` 记每轮；`status` 显示轮次与最佳 |
| 循环只是一个 while，让它收敛的一切都在它周围 | "everything that makes it converge lives around it" | `forge.py` 管状态、预算、停止 |

## 四、Code-driven AI illustrations（Simon Willison，2026，实操实录）

| 原文概念 | 原文 | 落点 |
|---|---|---|
| 不渲染就看不见错误 | "AI Studio doesn't render SVGs, so the models there can't spot visual mistakes" | `render` 不可跳过 |
| 人指出一处，"还有这几处" | "The text here doesn't fit the pill, fix it … Also these" | 修一类不修一个；`W_TEXT_SPILL` / `E_TEXT_SPILL` |
| 先查事实再做图 | "research details first" | 信息图：数据先核实，来源行必写 |
| 用图片搜索找参考 | "(image search for references)" | 参考图写进 `spec.use` / 目标状态 |
| 一切可编辑，能在设计软件里改 | "everything is editable … Inkscape or Adobe Illustrator" | 真 `<text>`、固定 `viewBox`、不用 foreignObject |
| 不止 SVG | "HTML and CSS, 2D HTML Canvas, Blender scripts, WebGPU shaders, PDF" | 本技能聚焦静态 2D 的 SVG；其余介质同一套闭环 |
| 图像模型的三个局限 | "weird glitches … text shapes directly … inherently flat" | 路由表 |
| 强模型出现后脚手架可以减少 | "another variant of the bitter lesson" | 硬约束是启动先验；模型越强，表可以越小 |

## 五、The Last Boring Slide（单文件 WebGL 演讲，2026）

| 概念 | 内容 | 落点 |
|---|---|---|
| 存在性证明 | 13 幕演讲是一个 HTML 文件，画面全部由代码现画 | 这条路可行 |
| 制品的结构 | 每幕 = 声明式的场景头（id、标题、转场、节拍、备注）+ 一个 `create()` 生成函数，架在共享引擎上 | `spec.json` + `gen.py` + `forge.py` 是同一个结构 |
| 同一生成器的多个状态 | 场景按"节拍"逐步展开，参数驱动 | 家族：共用生成器，种子驱动骨架与密度 |
| 每个画面为一个论点而生 | 多米诺讲复利，日历讲被进展重缩放的时间 | 信息图"标题即结论"；海报的画面要承载信息，不做装饰 |
| 画布上的出处纪律 | 每个数字带来源与日期；示意性画面标 "illustration" | 信息图的来源行；"示意数据"标注 |
| 总览与状态查询 | 内置缩略图总览；`info()` 回传当前场景与节拍 | `forge sheet`；`forge table` |
| "无聊"的是模板 | 开场是故意做得很无聊的议程页，之后画面接管 | 反模板：种子选骨架；差异来自结构而不是装饰 |

## 六、Kolmogorov 复杂度 与 Low-Complexity Art（Schmidhuber 等）

| 原文概念 | 原文 | 落点 |
|---|---|---|
| K 是最短程序的长度；换机器只差常数；不可计算 | "there is no single algorithm that can generate the shortest program" | 不求最短；只用代理比较同一张图的两个版本（representation.md §7） |
| 好图的两个目标，而且相互冲突 | "achieving two conflicting goals simultaneously" | 硬约束（看起来对）+ 向简偏置（描述短）——两者要同时要，不能只顾一头 |
| 看起来对是主观的 | "Goal 1 is clearly subjective … depends on a given observer" | 形式化的部分交给 `check`，残余的主观部分交给评审者 |
| 对机器观察者，"短"是客观的 | "if the human observer was another universal computer … eliminating subjectivity from Goal 2b" | 描述长度可以量：参数数、尺寸种类数 |
| 观者应能看出简洁 | "It should be easy for an informed observer to perceive the algorithmic simplicity" | 交付物自带说明：`<desc>` 写规则与参数；`gen.py` 可读 |
| 这是低复杂度**设计**，不是艺术 | "I use the expression low-complexity design … where no artistic purpose is pursued" | 本技能做的是素材设计，不谈艺术性 |
| 可接受但简单，比可接受但复杂难得多 | "I found it easier to come up with acceptable cartoons that appeared to be algorithmically complex." | 先抓本质：少量大图元 → 渲染 → 再加细节（SKILL §3） |
| 没有通用算法；初次结果不可预测 | "No universal algorithm for generating low-complexity art is known." | 必须闭环，不能一次成型 |
| 编码方案的三条准则 | "general enough … non-trivial drawings with a limited amount of information … implemented by a short algorithm and to be taught quickly" | 表示法的设计准则（representation.md §1） |
| 圆的两条并列理由 | "One reason is that a circle can be drawn by a very short algorithm. Another reason is that circles are something most humans can relate to" | 基元选择：短 + 人熟悉。是两个条件，不是一回事 |
| 圆文法 Rule 1–6 | "the deviations can be uniquely determined by a short algorithm" | 图标 playbook；`recipes.circle_lattice` |
| 少量大圆 = 少比特；小圆什么都能画但很贵 | "anything can be drawn … a lot of information would be required" | 元素数与尺寸种类进侧写；"堆细节是退路" |
| 对称是压缩 | "use drawing-specific symmetries … to further compress" | 对称的图标（锁、叹号、眼）天然更短 |
| 让简洁可见 | "graphically illustrate the algorithmic simplicity" | `view --ids`；模板里的规则注释 |
| 共享编码方案就是风格 | "cheaper to encode all cartoons simultaneously than to encode each cartoon separately" | 家族共用令牌与生成器 |
| 短程序自带一致性 | "the same short pieces of code have to be used repeatedly to generate all parts" | 复用率：尺寸种类数；2 的幂次阶梯 |
| 适用范围 | "successful cartooning using low-complexity drawings does not necessarily translate to other artistic disciplines" | 路由：图标、版式、图案走代码；照片不走 |
| 美是相对于观者的编码方案；原型 + 偏差 | "store a prototype face and code new faces by coding only the deviations" | 令牌是原型，种子与参数是偏差 |
| 美不等于有趣；有趣是有规律的意外 | "not only unexpected … but unexpected in a regular, non-random way" | 多样性：种子选骨架（意外），共用令牌（规律） |
| 好风格的两项准则 | "(1) it does not require many bits to be specified … (2) many different drawings … can be encoded efficiently" | 令牌设计的两条准则（representation.md §1） |
| 比例规则 | "Most rules are based on simple proportions" | 网格、字阶、间距用简单比例 |
| 分形景观是短而可懂的算法描述 | "relatively short and understandable algorithmic descriptions" | 噪声配方（纹理 playbook） |
| 算法工坊：快速出草图、评估、丢弃或改进 | "quickly generate sequences of … sketches … evaluate them … discard them or refine them" | **闭环的直接出处**；靠的是廉价算力 |
| 压缩后的体积是 K 的上界 | "the size of a self-extracting archive" | 文件体积只做参考；图元数不是描述长度 |
| 条件复杂度与互信息 | "the number of bits saved in describing y when x is already known" | 家族：每张图在令牌之上的描述要短 |
| 归一化压缩距离 | "approximating K by standard compressors … normalized compression distance" | `sheet --diversity` 的 `ncd` |
| 有用的图像充满模式 | "most of the 'useful' images generated by humans are full of patterns" | 路由按"必须逐像素指定的细节占比"，不是"照片 = 不可压缩" |
| 实用近似会破坏定理 | "most theorems in AIT break down" | 代理指标只报数，不判罪 |

## 七、Procedural Generation（Shaker / Togelius / Nelson《PCG in Games》、ITU 2013 课件、Red Blob Games、Wikipedia）

| 原文概念 | 原文 | 落点 |
|---|---|---|
| 用算法 + 参数 + 随机造内容 | "a method of creating data algorithmically as opposed to manually" | 生成器：`CONFIG` + `rng(seed)` |
| 方法家族：搜索式、构造式、分形与噪声、文法（教材另有规则、规划、约束求解、表示法、体验驱动、混合主动、评估生成器诸章） | 教材目录 12 章 | `recipes` 的分类；选法表（representation.md §4） |
| 参数有限必然重复 | "a fixed amount of parameters and assets, leading to repetition" | 种子驱动结构；`sheet --diversity` |
| 感知上的独特性 | "procedural oatmeal … lack the notion of perceived uniqueness" | 多样性最终按感知判断：能看图就看拼图，否则请用户看 |
| 五个问题：速度、可靠、可控、多样、创造 | "Speed … Reliability … Controllability … Diversity … Creativity" | `doctor`（速度）、`check` 零错误（可靠）、改令牌（可控）、`sheet`（多样）、评审（创造） |
| 一次成型 vs 生成后测试 | "generate, test for quality, and re-generate until the content is good enough" | 闭环 |
| 适应度引导新候选，而不只是通过与否 | "The test function returns a numeric fitness value (not just accept/reject)" | 问题清单带数值与位置，可排序可比较；但不合成一个总分 |
| 评估三分法：直接 / 基于模拟 / 交互 | "Direct / Simulation-based / Interactive" | `check` 是直接评估；像素统计是对渲染产物的直接测量（不冒称模拟）；评审是交互 |
| 地形局部性：小改动不该引发崩塌 | "Avoid: all small changes cause catastrophic fitness drops" | 改令牌不改坐标；表示决定地形 |
| 表示谱系：从坐标到种子 | "Very Indirectly: … Indirectly: random seed" | 先想清楚用哪几个参数描述这张图 |
| 好编码的性质 | "A large proportion of games in the encoding should be valid … High locality/editability" | 随便挑几个种子都应产出合法的图 |
| 构造性保证优先于测试 | "METAGAME aims for rough balance by construction" | 先量后放；能写进生成器的不变量不留给检查器 |
| 噪声方法在给定形式下可控性差 | "at least in the form presented here, these methods suffer from a certain lack of controllability" | 需求由外部断言施加（`spec.assert`）；带硬约束的布局用构造式 |
| 同一章：可控性正是搜索式方法的长处 | "This form of controllability is one of the strengths of search-based methods." | 闭环 |
| 多倍频叠加 | "run them several times, at multiple scales" | `recipes.fbm` |
| 按需求选方法 | 随机 → 丑；插值 → 平滑；多尺度 → 自然；带约束 → 搜索式 | representation.md 的选法表 |
| 文法：L-system、形状文法 | "Similar and recognisable, but not identical" | `recipes.lsystem` / `turtle`；家族的目标 |
| 很短的描述，无限的分辨率 | "Very short specification, yet infinite resolution!" | SVG 与参数化生成 |
| 我做了一个生成器，然后呢 | "I created a generator, now what?" | 生成器层面的自检（loop §5） |
| 可控性 = 输入的小改动如何改变输出 | "How small changes in the input alerts the output?" | 改一个令牌，看变化是否如预期 |
| 适应度函数可能欺骗、主观、昂贵、未知 | "deceptive / subjective / computationally-heavy / unknown" | 评审者不等于生成者；不自评绝对分 |
| 用人评排名拟合权重；成对比较 | "The weight vector was fit using cross-entropy" / "4-AFC" | 变体之间成对比较 |
| 声明式：说要什么，不说怎么做 | "Designers state their intent … Non-specified aspects may vary" | `spec` 写要什么，种子填其余 |
| 混合主动：锁定、部分设计、多解展示、用户疲劳 | "user can 'lock' geometry, computer changes rest" | 锁定已满意的令牌；给用户看拼图挑；不要让用户评太多 |
| 映射不可行时重新生成结构 | "If mapping is not feasible, generate a new space tree" | 骨架不对就换骨架，不修细节 |
| 种子只在特定算法下有意义 | "The map seed only has meaning in the context of the algorithm used to generate the map" | 生成器改了，旧种子不可比；日志记录 |
| 保证式的断言 | 规则保证每一关都可通 | `tiletest`、`must_work_at` 这类"保证"而非"评分" |

---

## 有意不落地的概念

诚实起见，下面这些在来源里出现、但本技能**没有**拿来当机制用：

| 概念 | 为什么不用 |
|---|---|
| Levin 通用搜索、时间有界复杂度 | 说明"搜索需要预算"，但它的机制（按程序长度分时）与本技能的循环无关，不作为工程形态引用 |
| μ+λ 进化策略、交叉、自适应 | 本技能的循环是"一个现任最佳 + 少量语义补丁"，套进化算法的术语没有操作意义 |
| L-system 的适应度演化 | 图标与纹理用构造式就够；演化文法留给真正需要的任务 |
| Chaitin Ω、逻辑深度、Solomonoff 归纳 | 纯理论背景 |
| ASP / 约束求解的具体语法 | 精神（剪枝而非采样后拒收）落在"先量后放"，不引入求解器 |
| 五个自检问题里的"速度"指标细节 | 只保留为 `doctor` 的链路检查 |

## 纠正过的误读

重写时发现旧版对来源有几处读反了，这里留档，免得再犯：

- **"两条判据都能写成程序检查"**——原文说"看起来对"是主观的；只有"短"在观察者是机器时才是客观的。
- **"照片的 K 接近上限，所以代码必输"**——原文说人类生成的有用图像充满模式；路由按"必须逐像素指定的细节占比"。
- **"合法图形规则 = 阈值表"**——圆文法是生成文法（画什么），阈值表是验收过滤器（拒什么）。
- **"少于三层必然平或脏"**——原文是开式级数，没有规定层数。
- **"教材四分法"**——教材是 12 章；四类方法是其中四章。
- **"可控性差"是噪声方法的天性**——原文限定"in the form presented here"，下一句就说搜索式方法可控性好。
