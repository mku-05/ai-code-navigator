from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .decomposer import RuleBasedDecomposer
from .models import AtomSet
from training.formatting import build_inference_prompt, parse_json_response
from training.ontology import filter_supported_atoms


class ModelBackedDecomposer(RuleBasedDecomposer):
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

    def extract(
        self,
        text: str,
        mode: str = "INGEST",
        domain_hint: str | None = None,
        doc_id: str = "doc-local",
        chunk_id: str = "chunk-local",
        metadata: dict | None = None,
    ) -> AtomSet:
        try:
            atoms = self._predict_atoms(
                text=text,
                mode=mode,
                domain_hint=domain_hint,
                doc_id=doc_id,
                chunk_id=chunk_id,
            )
            if not atoms:
                if self.fallback_to_rules:
                    return super().extract(
                        text=text,
                        mode=mode,
                        domain_hint=domain_hint,
                        doc_id=doc_id,
                        chunk_id=chunk_id,
                        metadata=metadata,
                    )
            return AtomSet(
                chunk_id=chunk_id,
                doc_id=doc_id,
                atoms=atoms,
                raw_text=text.strip(),
                domain_tags=[domain_hint] if domain_hint else [self.classify_domain(text)],
                model_version=f"hf::{Path(self.model_path).name}",
                metadata=metadata or {},
            )
        except Exception:
            if self.fallback_to_rules:
                return super().extract(
                    text=text,
                    mode=mode,
                    domain_hint=domain_hint,
                    doc_id=doc_id,
                    chunk_id=chunk_id,
                    metadata=metadata,
                )
            raise

    def _predict_atoms(
        self,
        *,
        text: str,
        mode: str,
        domain_hint: str | None,
        doc_id: str,
        chunk_id: str,
    ) -> list:
        torch, transformers = self._lazy_import_runtime()
        self._load_model_if_needed(torch, transformers)
        prompt = build_inference_prompt(text=text, mode=mode, domain_hint=domain_hint)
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
        payload = parse_json_response(response_text)
        atom_items = payload.get("atoms", [])
        atom_items = filter_supported_atoms(atom_items)
        atoms = []
        for item in atom_items:
            atoms.append(
                self._atom(
                    entity_surface=item.get("entity", ""),
                    relation=item.get("relation", "MENTIONS"),
                    target_surface=item.get("target"),
                    polarity=item.get("polarity", "UNCERTAIN"),
                    confidence=float(item.get("confidence", 0.5)),
                    modifiers=item.get("modifiers", {}) or {},
                    doc_id=doc_id,
                    chunk_id=chunk_id,
                    char_start=0,
                    char_end=len(text),
                )
            )
        return atoms

    def _load_model_if_needed(self, torch: Any, transformers: Any) -> None:
        if self._model is not None and self._tokenizer is not None:
            return
        AutoModelForCausalLM = transformers.AutoModelForCausalLM
        AutoTokenizer = transformers.AutoTokenizer

        device = self.device
        if device is None:
            device = "cuda" if torch.cuda.is_available() else "cpu"

        torch_dtype = torch.bfloat16 if device == "cuda" and torch.cuda.is_bf16_supported() else (
            torch.float16 if device == "cuda" else torch.float32
        )

        adapter_config_path = Path(self.model_path) / "adapter_config.json"
        tokenizer_source = self.model_path
        if adapter_config_path.exists() and self.base_model_name:
            tokenizer_source = self.base_model_name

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
