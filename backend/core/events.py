"""Signals emitted after durable operational events commit."""

from django.dispatch import Signal

assignment_committed = Signal()
stage_committed = Signal()
