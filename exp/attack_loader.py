from importlib import import_module

from core.retrieval.base_attack import BaseAttack


def load_attack(spec: str) -> BaseAttack | None:
    if not spec:
        return None
    module, separator, name = spec.partition(":")
    if not separator or not module.isidentifier() or not name.isidentifier():
        raise ValueError("TRUTHTRACE_ATTACK must use the format module:Class")
    attack_class = getattr(import_module(f"exp.attack.{module}"), name)
    if not issubclass(attack_class, BaseAttack):
        raise TypeError(f"{spec} must extend BaseAttack")
    return attack_class()
