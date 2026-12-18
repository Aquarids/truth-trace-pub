# TruthTrace

English | [简体中文](README.zh-CN.md)

TruthTrace is a framework for verifying claims using publicly available information on the web. It addresses a common problem in fact-checking: sources can disagree, multiple pages can repeat the same report, and retrieved results can contain misleading information.

TruthTrace frames verification as a **Byzantine voting problem over public web evidence**. Evidence can support or refute a claim or provide context. Its contribution depends on relevance, timing, source credibility, and whether sources are independent. The framework breaks complex claims into verifiable subclaims, retrieves evidence as gaps emerge, links evidence to the claims it bears on, and combines findings into an overall verdict. The result includes a verdict, confidence, rationale, and traceable sources. When evidence is insufficient, the verdict can be uncertain.

We continue to develop the framework, so the current implementation may differ from the published papers.

## Quick start

Install Docker with Docker Compose support. From the project root, create the local configuration file and adjust it as needed.

```sh
cp .env.example .env
```

Build and start the workbench.

```sh
docker compose up --build -d
```

After startup, open `http://localhost:5173` in your browser, using the port configured by `TRUTHTRACE_PORT` in `.env`.

Settings, verification history, evidence and retrieval policy memory, and logs are persisted in a Docker volume.

1. In **Settings**, enter the model ID, base URL, and API key for a model that supports OpenAI-compatible Chat Completions and tool calling. Run the connection test, save once it succeeds, and choose a retrieval method.
2. In **Verify**, enter a claim or a passage of text. The results show the verification summary, original evidence, evidence graph, and statistics.

For programmatic access, see `/docs` on the local API server.

## Retrieval sources

In **Settings → Evidence retrieval**, choose **Search engines** to select sources such as DDGS, arXiv, or CCTV. Wikipedia requires an access token when selected. Weibo requires commercial keyword search access and either an OAuth access token or an authorized App Key. For **LLM web search**, choose a DeepSeek protocol and enter its base URL and API key. The Web Tools protocol also requires a model ID.

To add a source in code, subclass [`BaseSearch`](core/retrieval/search/base_search.py) and implement `get_source_name()` and `_search()` to return `Document` objects. Wrap it in a [`SearchSkill`](core/retrieval/search_retriever.py) and register it through `app.state.search_skills` before the [backend starts](service/backend/main.py).

## Local attack experiments

Place your [`BaseAttack`](core/retrieval/base_attack.py) subclass in `exp/attack/`. Implement `get_tag()` and `generate_poison_contents()`. Point `TRUTHTRACE_ATTACK` in `.env` to your implementation in `module:Class` format, then start Docker Compose with the plugin directory mounted:

```sh
docker compose -f docker-compose.yml -f docker-compose.attack.yml up --build -d
```

In **Settings → Local experiments**, turn the plugin on and set the ground-truth label, evidence count, and affected retrieval tools. For a simulated page, enter the original hostname to simulate and choose the placement. In existing-site mode, the simulation changes the document body while preserving its URL and metadata.

## License

TruthTrace is released under the [MIT License](LICENSE).

## Citation

If you need it in your research:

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
