"""OpenCode-inspired floating modals for visual model selection (Ctrl+M) and shortcuts (F1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from rich.text import Text
from textual import events, on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Input, OptionList, Static
from textual.widgets.option_list import Option

from tico_llm.cli.i18n import t
from tico_llm.cli.tui_completer import fuzzy_score


@dataclass(frozen=True)
class ModelChoice:
    model_id: str
    title: str
    subtitle: str
    safe: bool
    downloaded: bool
    recommended: bool
    provider: str  # "auto" | "local" | "groq" | "gemini" | "openrouter"


def build_model_choices(
    catalog_payload: dict[str, Any] | None,
    status_payload: dict[str, Any] | None,
) -> list[ModelChoice]:
    """Assemble unified list of Auto, Local GGUF, and Cloud Free model targets."""
    choices: list[ModelChoice] = [
        ModelChoice(
            model_id="auto",
            title="auto (Roteador Inteligente)",
            subtitle="Seleciona automaticamente conforme o modo ativo e fallback local",
            safe=True,
            downloaded=True,
            recommended=False,
            provider="auto",
        )
    ]

    if catalog_payload:
        for item in catalog_payload.get("items", []):
            spec = item.get("model") or {}
            if spec.get("role") == "embedding":
                continue
            plan = item.get("plan") or {}
            mid = str(spec.get("id", ""))
            size_gb = float(spec.get("size_gb", 0.0))
            ctx = int(plan.get("ctx_size", 2048))
            ck = plan.get("cache_type_k", "q8_0")
            cv = plan.get("cache_type_v", "q8_0")
            ngl = int(plan.get("n_gpu_layers", 0))
            offload = "GPU full" if ngl >= 999 else (f"{ngl}L GPU" if ngl > 0 else "CPU")
            safe = bool(plan.get("fits_safely", True))
            dl = bool(item.get("downloaded", False))
            rec = bool(item.get("recommended", False))

            choices.append(
                ModelChoice(
                    model_id=mid,
                    title=f"{mid}{' *' if rec else ''}",
                    subtitle=f"{size_gb:.2f} GB · ctx {ctx} ({ck}/{cv}) · {offload}",
                    safe=safe,
                    downloaded=dl,
                    recommended=rec,
                    provider="local",
                )
            )

    if status_payload:
        for prov in status_payload.get("providers", []):
            pname = str(prov.get("name", ""))
            if pname == "local":
                continue
            pmodel = str(prov.get("model", ""))
            configured = bool(prov.get("configured", False))
            avail = bool(prov.get("available", False))
            cd = float(prov.get("cooldown_remaining_s", 0.0))
            state_txt = (
                t("tui.provider.available")
                if avail
                else (
                    f"cooldown {cd:.0f}s"
                    if cd > 0
                    else (t("tui.provider.configured") if configured else t("tui.provider.no_key"))
                )
            )
            choices.append(
                ModelChoice(
                    model_id=f"{pname}/{pmodel}",
                    title=f"{pname}/{pmodel}",
                    subtitle=f"Cloud Free ({pname.upper()}) · {state_txt}",
                    safe=True,
                    downloaded=configured,
                    recommended=False,
                    provider=pname,
                )
            )

    return choices


class ModelPickerModal(ModalScreen[str | None]):
    """Fuzzy-filterable model selector modal (`Ctrl+M` / `/model`)."""

    BINDINGS = [
        Binding("escape", "cancel", t("tui.modal.close"), show=False),
    ]

    def __init__(self, choices: list[ModelChoice], current_model: str) -> None:
        super().__init__()
        self.all_choices = choices
        self.current_model = current_model
        self._filtered: list[ModelChoice] = list(choices)

    def compose(self) -> ComposeResult:
        with Vertical(id="modal-dialog"):
            yield Static(t("tui.modal.model_title"), id="modal-title")
            yield Input(
                placeholder=t("tui.modal.model_filter"),
                id="modal-search",
            )
            yield OptionList(id="modal-list")
            yield Static(
                "↑/↓ navegar  ·  Enter carregar/selecionar  ·  Esc cancelar  (* recomendado)",
                id="modal-footer",
            )

    def on_mount(self) -> None:
        self._refresh_options("")
        self.query_one("#modal-search", Input).focus()

    def _render_choice(self, c: ModelChoice) -> Text:
        active = "● " if c.model_id == self.current_model else "  "
        text = Text()
        text.append(active, style="bold #3fb950" if c.model_id == self.current_model else "#636d82")
        text.append(f"{c.title:<28}", style="bold #e6eaf2")

        if c.provider == "local":
            dl_label = "✓ baixado  " if c.downloaded else "○ baixar   "
            dl_style = "#3fb950" if c.downloaded else "#7d879c"
            text.append(dl_label, style=dl_style)
            safe_label = "✓ seguro  " if c.safe else "⚠ swap    "
            safe_style = "#3fb950" if c.safe else "#e0a458"
            text.append(safe_label, style=safe_style)
        elif c.provider != "auto":
            cfg_label = "✓ chave ok " if c.downloaded else "○ s/ chave "
            text.append(cfg_label, style="#58a6ff" if c.downloaded else "#7d879c")

        text.append(c.subtitle, style="#7d879c")
        return text

    def _refresh_options(self, query: str) -> None:
        opt_list = self.query_one("#modal-list", OptionList)
        opt_list.clear_options()

        scored: list[tuple[int, ModelChoice]] = []
        for idx, choice in enumerate(self.all_choices):
            sc = fuzzy_score(query, f"{choice.model_id} {choice.subtitle}")
            if sc is not None:
                # Preserve catalog order when query is empty
                rank = (1000 - idx) if not query.strip() else sc
                scored.append((rank, choice))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        self._filtered = [c for _, c in scored]

        selected_idx = 0
        for idx, choice in enumerate(self._filtered):
            opt_list.add_option(Option(self._render_choice(choice), id=choice.model_id))
            if choice.model_id == self.current_model:
                selected_idx = idx

        if self._filtered:
            opt_list.highlighted = selected_idx

    @on(Input.Changed, "#modal-search")
    def _on_search_changed(self, event: Input.Changed) -> None:
        self._refresh_options(event.value)

    def on_key(self, event: events.Key) -> None:
        opt_list = self.query_one("#modal-list", OptionList)
        if event.key == "down":
            event.prevent_default()
            opt_list.action_cursor_down()
        elif event.key == "up":
            event.prevent_default()
            opt_list.action_cursor_up()
        elif event.key == "enter":
            event.prevent_default()
            idx = opt_list.highlighted
            if idx is not None and 0 <= idx < len(self._filtered):
                self.dismiss(self._filtered[idx].model_id)
            else:
                self.dismiss(None)

    @on(OptionList.OptionSelected, "#modal-list")
    def _on_option_selected(self, event: OptionList.OptionSelected) -> None:
        self.dismiss(event.option_id)

    def action_cancel(self) -> None:
        self.dismiss(None)


class HelpModal(ModalScreen[None]):
    """Compact Claude Code x OpenCode keyboard & command reference (`F1` / `/help`)."""

    BINDINGS = [
        Binding("escape", "close", t("tui.modal.close"), show=False),
        Binding("enter", "close", t("tui.modal.close"), show=False),
        Binding("q", "close", t("tui.modal.close"), show=False),
    ]

    def compose(self) -> ComposeResult:
        help_text = t("tui.modal.help_body")
        with Vertical(id="modal-dialog"):
            yield Static(t("tui.modal.help_title"), id="modal-title")
            yield Static(help_text)
            yield Static(t("tui.modal.help_footer"), id="modal-footer")

    def action_close(self) -> None:
        self.dismiss(None)


class ToolApprovalModal(ModalScreen[bool]):
    """Asks the user to allow or deny a write/exec tool the model requested."""

    BINDINGS = [
        Binding("y", "allow", t("tui.tools.allow"), show=True),
        Binding("enter", "allow", t("tui.tools.allow"), show=False),
        Binding("n", "deny", t("tui.tools.deny"), show=True),
        Binding("escape", "deny", t("tui.tools.deny"), show=False),
    ]

    def __init__(self, approval: dict[str, Any]) -> None:
        super().__init__()
        self._approval = approval

    def compose(self) -> ComposeResult:
        appr = self._approval
        with Vertical(id="modal-dialog"):
            yield Static(t("tui.tools.approval_title"), id="modal-title")
            yield Static(
                t(
                    "tui.tools.approval_body",
                    tool=appr.get("tool", "?"),
                    access=appr.get("access", "?"),
                )
            )
            yield Static(t("tui.tools.reason", reason=appr.get("reason", "")))
            yield Static(t("tui.tools.approval_footer"), id="modal-footer")

    def action_allow(self) -> None:
        self.dismiss(True)

    def action_deny(self) -> None:
        self.dismiss(False)
