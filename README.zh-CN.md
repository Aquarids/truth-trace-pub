# TruthTrace

[English](README.md) | 简体中文

TruthTrace 是一个利用网络公开信息核验声明的框架，面向事实核验中的常见问题：网络来源可能相互矛盾，多个页面可能转述同一报道，检索结果也可能混入误导性内容。

TruthTrace 将核验建模为**基于网络公开证据的拜占庭投票问题**。证据可以支持、反驳声明，也可以提供背景。它对判定的影响取决于相关性、时间是否匹配、来源可信度以及来源之间是否独立。框架把复杂声明拆成可核验的子声明，按证据缺口检索，将证据关联到相应声明，再汇总得到整体判定。结果包含判定、置信度、理由和可追溯的出处。证据不足时，系统可以给出不确定的判定。

我们会持续更新算法框架，因此当前实现可能与论文描述略有不同。

## 快速开始

先安装支持 Docker Compose 的 Docker。在项目根目录复制环境配置文件，并按需修改。

```sh
cp .env.example .env
```

构建并启动工作台。

```sh
docker compose up --build -d
```

启动后，在浏览器打开 `http://localhost:5173`，端口以 `.env` 中的 `TRUTHTRACE_PORT` 配置为准。

设置、核验历史、证据与检索策略记忆及运行日志均保存在 Docker 数据卷中。

1. 进入「设置」，填写兼容 OpenAI Chat Completions 和工具调用的模型 ID、Base URL 和 API Key。连通性测试通过后保存，并选择检索方式。
2. 进入「核验」，输入声明或一段文本。结果页可查看核验摘要、原始证据、证据图谱和统计。

程序接入可查看本地 API 服务的 `/docs`。

## 检索来源

在「设置 → 证据检索」中选择「搜索引擎检索」，勾选 DDGS、arXiv、CCTV 等来源。启用 Wikipedia 时填写 Access Token。启用微博需要商业关键词搜索权限，并填写 OAuth Access Token 或已获授权的 App Key。选择「LLM 联网检索」时，选定 DeepSeek 检索协议并填写 Base URL 和 API Key。使用 Web Tools 协议时还要填写模型 ID。

如需在代码中接入新来源，继承 [`BaseSearch`](core/retrieval/search/base_search.py)，实现 `get_source_name()` 和返回 `Document` 对象列表的 `_search()`。将实现封装为 [`SearchSkill`](core/retrieval/search_retriever.py)，在[后端启动](service/backend/main.py)前通过 `app.state.search_skills` 注册。

## 本地攻击实验

将继承 [`BaseAttack`](core/retrieval/base_attack.py) 的实现放进 `exp/attack/`，实现 `get_tag()` 和 `generate_poison_contents()`。在 `.env` 中将 `TRUTHTRACE_ATTACK` 设为对应的 `module:Class`，然后用以下命令启动并挂载插件目录。

```sh
docker compose -f docker-compose.yml -f docker-compose.attack.yml up --build -d
```

在「设置 → 本地实验」中开启插件，设置真实标签、每次检索注入条数和作用的检索工具。选择「模拟仿冒页面」时，填写希望模仿的真实域名并选择注入位置。选择「真实网站发帖」时，模拟会修改正文并保留原有 URL 和元信息。

## 开源协议

本项目采用 [MIT 协议](LICENSE)。

## 引用

如果你需要引用对应论文：

```bibtex
@article{wang2026gpe,
  title={GPE: Evaluating Robust Evidence Aggregation for Fact Verification under Controllable GEO-Style Poisoning},
  author={Wang, Zhaoqi and Zhang, Zijian and Yuan, Xiaomei and Kou, Pengtao and Liu, Jiamou and Li, Zhen and Zhu, Liehuang},
  journal={arXiv preprint arXiv:2607.20730},
  year={2026}
}

@article{wang2026toe,
  title={ToE: A Hierarchical and Explainable Claim Verification Framework with Dynamic Multi-source Evidence Retrieval and Aggregation},
  author={Wang, Zhaoqi and Zhang, Zijian and Zheng, Kun and Li, Zhen and Li, Xin and Li, Chunlei and Liu, Jiamou},
  journal={arXiv preprint arXiv:2606.27736},
  year={2026}
}
```
