"""Company-standard compliance checks for TC2-formatted steps."""

from __future__ import annotations

from dataclasses import dataclass, field

from hil_test_case_converter.pipeline.domain_config import DomainConfig
from hil_test_case_converter.pipeline.models import PipelineStep
from hil_test_case_converter.pipeline.repair import canonicalize_variable


@dataclass(slots=True)
class StepComplianceIssue:
    field: str
    message: str
    suggested_value: str = ""


@dataclass(slots=True)
class StepCompliance:
    compliant: bool
    issues: list[StepComplianceIssue] = field(default_factory=list)

    @property
    def status_label(self) -> str:
        return "Standard" if self.compliant else "Needs review"


def check_step(step: PipelineStep, config: DomainConfig) -> StepCompliance:
    """Validate one step against approved functions, arity, and canonical names."""

    step = step.normalized()
    issues: list[StepComplianceIssue] = []
    allowed = set(config.function_names)
    if step.function == "empty":
        return StepCompliance(compliant=True, issues=[])
    if step.function not in allowed:
        issues.append(
            StepComplianceIssue(
                field="function",
                message=f"Function {step.function!r} is not in the approved TC2 library.",
                suggested_value=config.function_names[0] if config.function_names else "",
            )
        )
        return StepCompliance(compliant=False, issues=issues)

    arity = config.function_arity.get(step.function, 5)
    # TC2 often leaves Unit/Ramp blank — treat trailing slots as optional capacity.
    required_count = {
        "xILInit": 1,
        "xILWrite": 2,
        "xILRead": 1,
        "xILReadCompare": 2,
        "wait": 1,
        "xILRevert": 1,
        "xILRevertAll": 0,
        "empty": 0,
    }.get(step.function, min(1, arity))
    params = [step.p1, step.p2, step.p3, step.p4, step.p5]
    for index in range(required_count):
        if not params[index]:
            issues.append(
                StepComplianceIssue(
                    field=f"p{index + 1}",
                    message=f"Required parameter P{index + 1} is empty for {step.function}.",
                )
            )
    for index in range(arity, 5):
        if params[index]:
            issues.append(
                StepComplianceIssue(
                    field=f"p{index + 1}",
                    message=f"P{index + 1} should be blank for {step.function}.",
                    suggested_value="",
                )
            )

    # Signal/variable naming for functions that take a channel in P1.
    if step.function in {"xILWrite", "xILRead", "xILReadCompare", "xILRevert"} and step.p1:
        canonical = canonicalize_variable(step.p1, config)
        lookup = config.alias_lookup()
        known = step.p1.lower() in lookup or canonical.lower() in {
            name.lower() for name in config.canonical_variables
        }
        if canonical != step.p1:
            issues.append(
                StepComplianceIssue(
                    field="p1",
                    message=f"Rename {step.p1!r} to company-standard {canonical!r}.",
                    suggested_value=canonical,
                )
            )
        elif not known and step.p1.lower() not in {"", "empty"}:
            # Unknown signal — flag for review but do not invent a value.
            issues.append(
                StepComplianceIssue(
                    field="p1",
                    message=f"Signal {step.p1!r} is not in the approved variable library.",
                )
            )

    return StepCompliance(compliant=not issues, issues=issues)


def summarize_compliance(
    steps: list[PipelineStep],
    config: DomainConfig,
) -> dict[str, int]:
    active = [step for step in steps if step.function and step.function != "empty"]
    issue_count = 0
    for step in active:
        result = check_step(step, config)
        issue_count += len(result.issues)
    return {
        "step_count": len(active),
        "issue_count": issue_count,
        "compliant_steps": sum(1 for step in active if check_step(step, config).compliant),
    }
