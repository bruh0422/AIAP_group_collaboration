"""
state_machine module - State Machine and Flow Engine for Multi-Agent Collaboration Demo.
"""

from typing import Any, Callable, Dict, List, Optional, Set, Union


class StateMachineError(Exception):
    """Raised when an invalid state transition or execution occurs."""
    pass


class StateMachine:
    """
    Lightweight finite state machine parser and executor.

    Supports states, events, transition callbacks, context evaluation, and action history.
    Designed for easy extension by multiple collaborators.
    """

    def __init__(self, initial_state: str):
        self.initial_state: str = initial_state
        self.current_state: str = initial_state
        self.states: Set[str] = {initial_state}
        # Transitions map: (from_state, event) -> to_state
        self.transitions: Dict[tuple[str, str], str] = {}
        # Callbacks on transition: (from_state, event) -> callback(context)
        self.callbacks: Dict[tuple[str, str], List[Callable[[Dict[str, Any]], None]]] = {}
        self.history: List[tuple[str, str, str]] = []
        # Stored context from transitions
        self.last_context: Optional[dict[str, Any]] = None

    def add_state(self, state: str) -> None:
        """Register a new state name."""
        self.states.add(state)

    def add_transition(
        self,
        from_state: str,
        event: str,
        to_state: str,
        callback: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> None:
        """
        Define a valid transition from one state to another triggered by an event.
        """
        self.states.add(from_state)
        self.states.add(to_state)
        self.transitions[(from_state, event)] = to_state

        if callback is not None:
            if (from_state, event) not in self.callbacks:
                self.callbacks[(from_state, event)] = []
            self.callbacks[(from_state, event)].append(callback)

    def can_trigger(self, event: str) -> bool:
        """Check if an event can be triggered from current state."""
        return (self.current_state, event) in self.transitions

    def trigger(self, event: str, context: Optional[dict[str, Any]] = None) -> str:
        """
        Trigger an event to transition the state.
        
        Args:
            event: Event name triggering the transition.
            context: Optional context dictionary (dict | None) passed to callbacks and retained.

        Returns:
            The new state string.
        """
        key = (self.current_state, event)
        if key not in self.transitions:
            raise StateMachineError(
                f"Invalid transition: Cannot trigger event '{event}' from state '{self.current_state}'"
            )

        next_state = self.transitions[key]
        prev_state = self.current_state
        self.current_state = next_state
        self.history.append((prev_state, event, next_state))
        self.last_context = context

        ctx = context if context is not None else {}
        for cb in self.callbacks.get(key, []):
            cb(ctx)

        return self.current_state

    def reset(self) -> None:
        """Reset state machine back to initial state and clear transition history."""
        self.current_state = self.initial_state
        self.history.clear()
        self.last_context = None
