"""Exceptions raised by ClaimGate."""


class ClaimGateError(Exception):
    """Base class for every ClaimGate error."""


class PilotsNotDone(ClaimGateError):
    """A stage B command was called before all three pilots were recorded."""


class SplitError(ClaimGateError):
    """A split was misused: overwritten, tampered with or read without a purpose."""


class TrainingGuardError(ClaimGateError):
    """Training was given an example that is not in the train part."""


class TooLongError(ClaimGateError):
    """A training conversation is longer than max_length."""


class PriceMissing(ClaimGateError):
    """A model has no entry in the price file."""


class StrongModelCheckFailed(ClaimGateError):
    """The strong model misread the known total it is asked before a batch."""


class AuthorizationError(ClaimGateError):
    """An authorisation could not be created."""


class LedgerError(ClaimGateError):
    """The ledger refused an authorisation or a payment. Nothing was paid by that call."""


class CalibrationError(ClaimGateError):
    """Calibration was run on the wrong claims, without some answers, or a second time."""


class BundleError(ClaimGateError):
    """A release bundle doesn't match its files, or a release step was refused."""


class BreakerOpen(ClaimGateError):
    """The strong model failed too often, so it is not called for a while."""


class BudgetSpent(ClaimGateError):
    """The next call could pass the spending limit."""


class NotStored(ClaimGateError):
    """There is no stored answer for this image. Says nothing about the model's health."""


class ServiceError(ClaimGateError):
    """The service is set up wrongly, or a claim was not in the expected state."""


class AttackRunError(ClaimGateError):
    """An attack run can't start, was stopped, or can't be reported yet."""
