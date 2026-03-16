from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .coding_decomposer import RuleBasedCodeDecomposer
from .coding_models import CodeAtom
from .coding_schema import SUPPORTED_CODE_RELATIONS, filter_supported_code_atoms, is_plausible_code_surface


# Inlined from training.coding_formatting to avoid dependency on training module
CODING_SYSTEM_PROMPT = (
    "You are a coding-task decomposition model for the Semantic Decomposition Index (SDI). "
    "Read the coding request and output exactly one compact JSON object with the top-level shape "
    '{"atoms":[{"entity":str,"relation":"'
    + "|".join(SUPPORTED_CODE_RELATIONS)
    + '","target":str|null,"confidence":float,"modifiers":{...}}],"domain_hint":str|null}. '
    "Use only those relation values. "
    "Emit the smallest useful set of atoms needed to localize implementation, tests, config, or compatibility constraints. "
    "Do not output explanations or markdown. "
    'Example 1 INPUT: {"mode":"PLAN","domain_hint":"coding","text":"Add retry logic to GitHubClient and update client tests."} '
    'OUTPUT: {"atoms":[{"entity":"GitHubClient","relation":"IMPLEMENTS","target":"retry logic","confidence":0.95,"modifiers":{}},{"entity":"GitHubClient","relation":"TESTS","target":"client tests","confidence":0.9,"modifiers":{}}],"domain_hint":"coding"} '
    'Example 2 INPUT: {"mode":"PLAN","domain_hint":"coding","text":"Serve the React app from the backend root path without breaking SPA fallback."} '
    'OUTPUT: {"atoms":[{"entity":"React app","relation":"IMPLEMENTS","target":"backend root path","confidence":0.95,"modifiers":{}},{"entity":"SPA fallback","relation":"PRESERVES","target":"backward compatibility","confidence":0.9,"modifiers":{}}],"domain_hint":"coding"}'
)


def build_coding_inference_prompt(text: str, mode: str = "PLAN", domain_hint: str | None = "coding") -> str:
    """Build inference prompt for the coding decomposer model."""
    payload = {
        "mode": mode,
        "domain_hint": domain_hint,
        "text": text,
    }
    return f"{CODING_SYSTEM_PROMPT}\nINPUT:{json.dumps(payload, ensure_ascii=False, separators=(',', ':'))}\nOUTPUT:"


def parse_coding_json_response(text: str) -> dict[str, Any]:
    """Parse JSON response from the model, removing markdown code blocks if present."""
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?", "", cleaned, flags=re.IGNORECASE).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()

    brace_start = cleaned.find("{")
    if brace_start == -1:
        raise ValueError("No JSON object found in model response")
    brace_end = cleaned.rfind("}")
    if brace_end == -1 or brace_end < brace_start:
        raise ValueError("No complete JSON found in model response")
    payload = json.loads(cleaned[brace_start : brace_end + 1])
    if "atoms" not in payload:
        raise ValueError("Model JSON must contain an 'atoms' field")
    return payload


class ModelBackedCodeDecomposer(RuleBasedCodeDecomposer):
    def __init__(
        self,
        model_path: str | Path,
        *,
        base_model_name: str | None = None,
        device: str | None = None,
        max_new_tokens: int = 256,
        temperature: float = 0.0,
        fallback_to_rules: bool = True,
    ) -> None:
        super().__init__()
        self.model_path = str(model_path)
        self.base_model_name = base_model_name
        self.device = device
        self.max_new_tokens = max_new_tokens
        self.temperature = temperature
        self.fallback_to_rules = fallback_to_rules
        self._tokenizer = None
        self._model = None

    def extract(self, request: str) -> list[CodeAtom]:
        rule_atoms = super().extract(request)
        try:
            atoms = self._predict_atoms(request)
            atoms = self._stabilize_atoms(request, atoms, rule_atoms)
            if atoms:
                return atoms
            if not self.fallback_to_rules:
                return []
        except Exception:
            if not self.fallback_to_rules:
                raise
        return rule_atoms

    def _predict_atoms(self, request: str) -> list[CodeAtom]:
        torch, transformers = self._lazy_import_runtime()
        self._load_model_if_needed(torch, transformers)
        prompt = build_coding_inference_prompt(text=request, mode="PLAN", domain_hint="coding")
        encoded = self._tokenizer(prompt, return_tensors="pt")
        if self._model.device.type != "cpu":
            encoded = {key: value.to(self._model.device) for key, value in encoded.items()}

        generate_kwargs = {
            **encoded,
            "max_new_tokens": self.max_new_tokens,
            "do_sample": self.temperature > 0.0,
            "eos_token_id": self._tokenizer.eos_token_id,
            "pad_token_id": self._tokenizer.pad_token_id,
        }
        if self.temperature > 0.0:
            generate_kwargs["temperature"] = max(self.temperature, 1e-5)

        with torch.no_grad():
            generated = self._model.generate(**generate_kwargs)

        prompt_length = encoded["input_ids"].shape[1]
        response_text = self._tokenizer.decode(
            generated[0][prompt_length:],
            skip_special_tokens=True,
        )
        payload = parse_coding_json_response(response_text)
        atoms = [
            CodeAtom(
                entity=str(item.get("entity") or "").strip(),
                relation=str(item.get("relation") or "MODIFIES").strip().upper(),
                target=str(item.get("target")).strip() if item.get("target") is not None else None,
                confidence=float(item.get("confidence", 0.5)),
                modifiers=dict(item.get("modifiers", {}) or {}),
            )
            for item in payload.get("atoms", [])
            if str(item.get("entity") or "").strip()
        ]
        return filter_supported_code_atoms(atoms)

    def _stabilize_atoms(
        self,
        request: str,
        predicted_atoms: list[CodeAtom],
        rule_atoms: list[CodeAtom],
    ) -> list[CodeAtom]:
        request_terms = {term.lower() for term in self.extract_support_terms(request)}
        request_terms.update(token.lower() for token in re.findall(r"[A-Za-z0-9_./-]+", request) if len(token) >= 3)
        stabilized: list[CodeAtom] = []
        for atom in predicted_atoms:
            normalized_relation = atom.relation.strip().upper()
            if normalized_relation not in SUPPORTED_CODE_RELATIONS:
                continue
            entity = self._normalize_atom_surface(atom.entity)
            target = self._normalize_atom_surface(atom.target)
            if not entity:
                continue
            if target and not is_plausible_code_surface(target):
                target = None
            if not self._is_request_anchored(entity, request_terms) and not self._is_request_anchored(target, request_terms):
                continue
            rule_support_terms = next(
                (
                    candidate.modifiers.get("support_terms", [])
                    for candidate in rule_atoms
                    if candidate.relation == normalized_relation and isinstance(candidate.modifiers.get("support_terms"), list)
                ),
                [],
            )
            modifiers = dict(atom.modifiers)
            if not isinstance(modifiers.get("support_terms"), list) or not modifiers.get("support_terms"):
                modifiers["support_terms"] = list(rule_support_terms)
            stabilized.append(
                CodeAtom(
                    entity=entity,
                    relation=normalized_relation,
                    target=target,
                    confidence=float(atom.confidence),
                    evidence=atom.evidence,
                    modifiers=modifiers,
                )
            )

        if not stabilized:
            return rule_atoms

        merged = filter_supported_code_atoms([*stabilized, *rule_atoms])
        if not merged:
            return rule_atoms
        return merged

    @staticmethod
    def _normalize_atom_surface(value: str | None) -> str | None:
        if not is_plausible_code_surface(value):
            return None
        assert value is not None
        normalized = " ".join(value.strip().split())
        normalized = re.sub(r"\s+", " ", normalized).strip(" ,.;:")
        if re.fullmatch(r"[A-Z][a-z]+", normalized):
            return None
        return normalized or None

    @staticmethod
    def _is_request_anchored(value: str | None, request_terms: set[str]) -> bool:
        if not value:
            return False
        lowered = value.lower()
        if lowered in request_terms:
            return True
        tokens = [token.lower() for token in re.findall(r"[A-Za-z0-9_./-]+", value) if len(token) >= 3]
        return any(token in request_terms for token in tokens)

    def _load_model_if_needed(self, torch: Any, transformers: Any) -> None:
        if self._model is not None and self._tokenizer is not None:
            return
        AutoModelForCausalLM = transformers.AutoModelForCausalLM
        AutoTokenizer = transformers.AutoTokenizer

        device = self.device or ("cuda" if torch.cuda.is_available() else "cpu")
        torch_dtype = torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else (
            torch.float16 if device == "cuda" else torch.float32
        )

        adapter_config_path = Path(self.model_path) / "adapter_config.json"
        tokenizer_source = self.base_model_name if adapter_config_path.exists() and self.base_model_name else self.model_path

        self._tokenizer = AutoTokenizer.from_pretrained(tokenizer_source)
        if self._tokenizer.pad_token is None:
            self._tokenizer.pad_token = self._tokenizer.eos_token

        if adapter_config_path.exists():
            from peft import PeftConfig, PeftModel

            peft_config = PeftConfig.from_pretrained(self.model_path)
            base_model_name_or_path = self.base_model_name or peft_config.base_model_name_or_path
            base_model = AutoModelForCausalLM.from_pretrained(
                base_model_name_or_path,
                dtype=torch_dtype,
            )
            self._model = PeftModel.from_pretrained(base_model, self.model_path)
        else:
            self._model = AutoModelForCausalLM.from_pretrained(
                self.model_path,
                dtype=torch_dtype,
            )
        self._model.to(device)
        self._model.eval()

    @staticmethod
    def _lazy_import_runtime() -> tuple[Any, Any]:
        import torch
        import transformers

        return torch, transformers
