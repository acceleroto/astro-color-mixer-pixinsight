"""Mutable editor state and immutable recipe construction for the Qt UI."""

from __future__ import annotations

from dataclasses import dataclass, field, replace

from ..models import (
    AdvancedParameters,
    EffectParameters,
    LassoGeometry,
    LassoPoint,
    LocalPass,
    ProcessingRecipe,
    ProtectionParameters,
)


@dataclass
class EditorState:
    """Own all editable UI values and expose safe recipe snapshots."""

    params: EffectParameters = field(default_factory=EffectParameters)
    advanced: AdvancedParameters = field(default_factory=AdvancedParameters)
    protection: ProtectionParameters = field(default_factory=ProtectionParameters)
    local_passes: list[LocalPass] = field(default_factory=list)
    active_lasso: LassoGeometry | None = None
    active_local_params: EffectParameters | None = None
    active_local_advanced: AdvancedParameters | None = None
    active_local_protection: ProtectionParameters | None = None
    editing_local: bool = False
    preview_mode: str = "Preview"
    show_before: bool = False

    @property
    def visible_params(self) -> EffectParameters:
        """Return the global or pending-local values shown by the sliders."""

        if self.editing_local and self.active_local_params is not None:
            return self.active_local_params
        return self.params

    @property
    def visible_advanced(self) -> AdvancedParameters:
        if self.editing_local and self.active_local_advanced is not None:
            return self.active_local_advanced
        return self.advanced

    @property
    def visible_protection(self) -> ProtectionParameters:
        if self.editing_local and self.active_local_protection is not None:
            return self.active_local_protection
        return self.protection

    def set_visible_params(self, params: EffectParameters) -> None:
        if self.editing_local:
            self.active_local_params = params
        else:
            self.params = params

    def set_visible_advanced(self, values: AdvancedParameters) -> None:
        if self.editing_local:
            self.active_local_advanced = values
        else:
            self.advanced = values

    def set_visible_protection(self, values: ProtectionParameters) -> None:
        if self.editing_local:
            self.active_local_protection = values
        else:
            self.protection = values

    def begin_local_edit(self) -> None:
        """Start a neutral local adjustment without changing the global pass."""

        self.editing_local = True
        self.active_lasso = LassoGeometry(
            feather=self.visible_lasso_feather,
            inverted=False,
        )
        global_params = self.params
        self.active_local_params = EffectParameters(
            texture=0,
            clarity=0,
            dehaze=0,
            texture_mode=global_params.texture_mode,
            clarity_mode=global_params.clarity_mode,
            dehaze_mode=global_params.dehaze_mode,
        )
        self.active_local_advanced = self.advanced
        self.active_local_protection = self.protection

    @property
    def visible_lasso_feather(self) -> float:
        return self.active_lasso.feather if self.active_lasso is not None else 75.0

    def set_lasso_points(self, points: tuple[LassoPoint, ...]) -> None:
        current = self.active_lasso or LassoGeometry()
        self.active_lasso = LassoGeometry(
            points=points,
            feather=current.feather,
            inverted=current.inverted,
        )

    def set_lasso_feather(self, feather: float) -> None:
        current = self.active_lasso or LassoGeometry()
        self.active_lasso = LassoGeometry(
            points=current.points,
            feather=feather,
            inverted=current.inverted,
        )

    def invert_lasso(self) -> None:
        current = self.active_lasso or LassoGeometry()
        self.active_lasso = replace(current, inverted=not current.inverted)

    def cancel_local_edit(self) -> None:
        self.active_lasso = None
        self.active_local_params = None
        self.active_local_advanced = None
        self.active_local_protection = None
        self.editing_local = False

    def commit_local_edit(self) -> bool:
        """Commit the pending local pass when its geometry and effect are valid."""

        if (
            not self.editing_local
            or self.active_lasso is None
            or not self.active_lasso.is_valid
            or self.active_local_params is None
            or not self.active_local_params.has_effect
        ):
            return False
        self.local_passes.append(
            LocalPass(
                params=self.active_local_params,
                advanced=self.active_local_advanced or self.advanced,
                protection=self.active_local_protection or self.protection,
                lasso=self.active_lasso,
            )
        )
        self.cancel_local_edit()
        return True

    def pending_local_pass(self) -> LocalPass | None:
        if (
            not self.editing_local
            or self.active_lasso is None
            or not self.active_lasso.is_valid
            or self.active_local_params is None
            or not self.active_local_params.has_effect
        ):
            return None
        return LocalPass(
            params=self.active_local_params,
            advanced=self.active_local_advanced or self.advanced,
            protection=self.active_local_protection or self.protection,
            lasso=self.active_lasso,
        )

    def recipe(self, *, include_pending: bool = True) -> ProcessingRecipe:
        """Snapshot the editor, optionally including the visible pending pass."""

        passes = list(self.local_passes)
        if include_pending:
            pending = self.pending_local_pass()
            if pending is not None:
                passes.append(pending)
        return ProcessingRecipe(
            params=self.params,
            advanced=self.advanced,
            protection=self.protection,
            local_passes=tuple(passes),
        )

    def delete_local_pass(self, index: int) -> bool:
        if not 0 <= index < len(self.local_passes):
            return False
        del self.local_passes[index]
        return True

    def clear_local_passes(self) -> None:
        self.local_passes.clear()

    def load_recipe(self, recipe: ProcessingRecipe) -> None:
        self.params = recipe.params
        self.advanced = recipe.advanced
        self.protection = recipe.protection
        self.local_passes = list(recipe.local_passes)
        self.cancel_local_edit()

    def reset_recipe(self) -> None:
        self.params = EffectParameters()
        self.advanced = AdvancedParameters()
        self.protection = ProtectionParameters()
        self.local_passes.clear()
        self.cancel_local_edit()


__all__ = ["EditorState"]
