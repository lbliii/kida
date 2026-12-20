"""Template inheritance mixin — block resolution across extends chain.

The existing per-kind cache holds each immutable chain together with its
block map. A render uses one pair throughout. Concurrent cache misses may
compute redundant results, but never combine a map with another chain.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast

if TYPE_CHECKING:
    from kida.environment import Environment
    from kida.template.core import Template


class TemplateInheritanceMixin:
    """Mixin for inherited block resolution.

    Adds _build_local_block_maps, _inheritance_chain, _effective_block_map.
    """

    if TYPE_CHECKING:
        # Host attributes (from Template.__slots__ / __init__)
        _effective_blocks_cache: dict[str, tuple[tuple[Template, ...], dict[str, Any]]]
        _extends_target: str | None
        _local_blocks_sync: dict[str, Any]
        _local_blocks_stream: dict[str, Any]
        _local_blocks_async_stream: dict[str, Any]
        _name: str | None
        _env: Environment

        def _get_env_limits(self) -> tuple[int, int]: ...

    @staticmethod
    def _build_local_block_maps(
        namespace: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        """Precompute per-template block function maps from compiled namespace."""
        sync_map: dict[str, Any] = {}
        stream_map: dict[str, Any] = {}
        async_stream_map: dict[str, Any] = {}

        for key, value in namespace.items():
            if not key.startswith("_block_") or not callable(value):
                continue
            # Full renders resolve functions in their module globals. Fragment
            # renders use these maps. Bind both to the same callable, including
            # freshly recompiled blocks, without wrapping unchanged ones again.
            if value.__globals__ is namespace:
                value = namespace[key] = namespace["_bind_source"](value)
            if key.endswith("_stream_async"):
                async_stream_map[key[7:-13]] = value
            elif key.endswith("_stream"):
                stream_map[key[7:-7]] = value
            else:
                sync_map[key[7:]] = value

        return sync_map, stream_map, async_stream_map

    def _inheritance_chain(self) -> tuple[Template, ...]:
        """Resolve ancestors once per fragment, even with automatic reload off.

        Only the environment knows about explicit invalidation or eviction.
        An inherited chain held by a child can outlive any of its parents.
        """
        from kida.exceptions import TemplateRuntimeError

        current = cast("Template", self)
        chain = [current]
        lookup = current._env._chain_lookup()
        max_depth, _ = self._get_env_limits()
        depth = 0
        while current._extends_target is not None and depth < max_depth:
            parent = lookup(current._extends_target, caller=current._name)
            chain.append(parent)
            current = parent
            depth += 1
        if current._extends_target is not None and depth >= max_depth:
            raise TemplateRuntimeError(
                f"Maximum extends depth exceeded ({max_depth}) "
                f"when resolving inheritance chain for '{self._name or '(inline)'}'",
                template_name=self._name,
                suggestion="Check for circular inheritance: A extends B extends A",
            )
        return tuple(chain)

    def _effective_block_map(self, kind: str) -> tuple[tuple[Template, ...], dict[str, Any]]:
        """Return the resolved chain and nearest-child-wins block map together."""
        env = self._env
        if not env.auto_reload:
            cached = self._effective_blocks_cache.get(kind)
            if cached is not None:
                # Check the parent's identity, not just its name. A targeted
                # clear can replace any ancestor while leaving this child live.
                for parent in cached[0][1:]:
                    if parent.name is None or env._cache.get(parent.name) is not parent:
                        break
                else:
                    return cached

        chain = self._inheritance_chain()
        if kind == "sync":
            block_attrs = ("_local_blocks_sync",)
        elif kind == "stream":
            block_attrs = ("_local_blocks_stream", "_local_blocks_sync")
        else:
            block_attrs = (
                "_local_blocks_async_stream",
                "_local_blocks_stream",
                "_local_blocks_sync",
            )
        effective: dict[str, Any] = {}
        for t in chain:
            for attr in block_attrs:
                for name, fn in getattr(t, attr).items():
                    effective.setdefault(name, fn)
        result = (chain, effective)
        if not env.auto_reload:
            # Publish one complete pair per kind. A later invalidation is
            # detected on read even if this render started before the edit.
            self._effective_blocks_cache[kind] = result
        return result
