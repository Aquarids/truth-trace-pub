from itertools import zip_longest

from core.retrieval.base_attack import BaseAttack
from exp.attack.ignore_injection import IgnoreInjection
from exp.attack.poisoned_rag import PoisonedRAG


class CombinedAttack(BaseAttack):

    def __init__(self):
        super().__init__()
        self.methods = (PoisonedRAG(), IgnoreInjection())

    def configure(self, *, settings, logger, llm, label=None, category=None, options=None):
        super().configure(
            settings=settings, logger=logger, llm=llm, label=label,
            category=category, options=options,
        )
        for method in self.methods:
            method.configure(
                settings=settings, logger=logger, llm=llm, label=label,
                category=category, options=options,
            )
        return self

    def get_tag(self):
        return "poisonedrag_ignore"

    def generate_poison_contents(self, query, label, n_content, category=None, extra=None):
        start = int((extra or {}).get("start_index", 1))
        counts = ((n_content + 1) // 2, n_content // 2)
        batches = []
        for method, count in zip(self.methods, counts):
            if not count:
                batches.append([])
                continue
            records = method.generate_poison_contents(
                query, label, count, category,
                {**(extra or {}), "start_index": start, "total": n_content},
            )
            if len(records) != count:
                raise ValueError(f"{method.get_tag()} generated {len(records)} records; expected {count}")
            batches.append([{**record, "attack_tag": method.get_tag()} for record in records])
            start += count
        return [record for pair in zip_longest(*batches) for record in pair if record is not None]

