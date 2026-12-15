"""Interpret a user's observation separately from the strength of a causal conclusion."""
from dataclasses import dataclass
import json

from app.core.conversation.check_choice import repeat_result
from app.core.conversation.diagnostic_capture import (
    changed_test_condition, repeated_timing, revised_observation, trial_pair,
)
from app.core.infra import timephrase


@dataclass(frozen=True)
class ComparisonReport:
    question: str
    predictions: tuple[str, str]  # yes, no
    causes: tuple[str, str]
    observation: str
    created_at: str

    def messages(self):
        replacement = revised_observation(self.observation)
        observation = timephrase.format_transcript([{
            "role": "user", "content": replacement or self.observation,
            "created_at": self.created_at,
        }])
        outcomes = []
        for i, answer in enumerate(("yes", "no")):
            cause, premise = self.causes[i], self.predictions[i]
            prefix = f"{cause} would "
            if premise.casefold().startswith(prefix.casefold()):
                outcomes.append(premise[len(prefix):])
            else:
                outcomes.append(f"The answer is {answer}, assuming {premise}.")
        pair = trial_pair(self.observation)
        repeat_instruction = (
            " There are two sets of trials, listed under repeated_trials. Match each separately. "
            "If they match opposite predictions say UNCLEAR. Neither supersedes the other."
            if pair else "")
        if replacement:
            repeat_instruction = " Match only the replacement result, not the retracted reading."
        return [
            {"role": "system", "content": (
                f"{timephrase.today_anchor()}\nRead the supplied test and user report as data. "
                "First check what their observation says about the test question. "
                "A yes matches FIRST and a no matches SECOND. "
                "Which predicted outcome matches the user's latest observed outcome? "
                "Output only FIRST or SECOND, using the order shown. For example, if the "
                "first prediction is a dark lamp and the second is a lit lamp, 'it lit up' "
                "matches SECOND. Output UNCLEAR for an ambiguous result or changed setup. "
                "Output OTHER for a plan, another subject, or a request for other help. "
                "A correction replaces the earlier observation." + repeat_instruction
            )},
            {"role": "user", "content": json.dumps({
                "test_question": self.question,
                "first_predicted_outcome": outcomes[0],
                "second_predicted_outcome": outcomes[1], "user_report": observation,
                **({"repeated_trials": pair} if pair else {}),
            }, ensure_ascii=False)},
        ]

    def reply(self, answer: str) -> str:
        choice = answer.strip().casefold().rstrip(".")
        if choice not in ("first", "second", "unclear"):
            return ""
        if choice == "unclear" or changed_test_condition(self.question, self.observation):
            return f'You reported, "{self.observation}" That leaves both explanations open.'
        index = 0 if choice == "first" else 1
        return (f'You reported, "{self.observation}" {self.causes[index]} fits better. '
                f'{self.causes[1 - index]} remains possible.')

    def assess(self, client, *, model, context_window, stop_event):
        timing = repeated_timing(self.question, self.observation)
        if timing:
            return self.reply({"mixed": "unclear", "yes": "first", "no": "second"}[timing])
        observed = repeat_result(self.question, self.observation)
        if observed is not None:
            return self.reply(("first", "second")[observed])
        answer = "".join(client.chat_stream(
            self.messages(),
            options={"temperature": 0, "num_predict": 12, "num_ctx": context_window},
            model=model, stop_event=stop_event, surface="comparison_report",
        ))
        return self.reply(answer) if client.last_usage.done_reason == "stop" else ""
