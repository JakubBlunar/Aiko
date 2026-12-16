"""L30c: what did that answer say about the belief?

The riskiest component in the hypothesis loop, because a false *confirm*
does not merely record something wrong -- it adds a source, which pushes
the belief through L3's promotion gate and turns a bad guess into
something Aiko states about the user as settled. So most of these tests
are about the confirm side specifically: that it needs positive evidence
from the model, that every failure path lands somewhere else, and that
the opposition guard can only ever weaken it.
"""
from __future__ import annotations

import json
import unittest
from typing import Any

import numpy as np

from app.core.concepts.answer_adjudicator import (
    CONFIRM,
    CORRECT,
    DENY,
    UNCLEAR,
    adjudicate,
    looks_like_an_answer,
)

_BELIEF = "Jacob treats walking as thinking time"


class _FakeOllama:
    """``chat_stream`` stub yielding one canned response per call."""

    def __init__(self, *payloads: str) -> None:
        self._payloads = list(payloads)
        self.calls: list[list[dict[str, Any]]] = []

    def chat_stream(self, messages, **kwargs):
        self.calls.append(messages)
        if not self._payloads:
            raise AssertionError("adjudicator called more times than staged")
        raw = self._payloads.pop(0)
        try:
            value = json.loads(raw)
            if isinstance(value, dict):
                value.setdefault("evidence", messages[-1]["content"].split("THEIR REPLY: ")[-1])
                raw = json.dumps(value)
        except json.JSONDecodeError:
            pass
        yield raw


class _RaisingOllama:
    def __init__(self) -> None:
        self.calls = 0

    def chat_stream(self, messages, **kwargs):
        self.calls += 1
        raise RuntimeError("model is down")
        yield ""  # pragma: no cover - unreachable, keeps this a generator


def _json(verdict: str, restated: str = "", reason: str = "r") -> str:
    return (
        f'{{"verdict": "{verdict}", "restated": "{restated}", '
        f'"reason": "{reason}"}}'
    )


def _run(payload: str, reply: str = "yeah, pretty much", **kw):
    ollama = _FakeOllama(payload)
    kw.setdefault("question", "Does walking help you think?")
    verdict = adjudicate(
        belief=_BELIEF, reply=reply, ollama=ollama, model="m", **kw,
    )
    return verdict, ollama


class VerdictTests(unittest.TestCase):
    def test_confirm(self) -> None:
        verdict, _ = _run(_json("CONFIRM"))
        self.assertEqual(verdict.verdict, CONFIRM)
        self.assertTrue(verdict.used_llm)
        self.assertTrue(verdict.settles)

    def test_only_the_observation_does_not_settle_a_purpose(self):
        for connector in ("to enjoy the scenery", "because the scenery helps"):
            client = _FakeOllama(_json("CONFIRM"))
            result = adjudicate(belief="Ren cycles home " + connector,
                                question="Do you cycle home " + connector + "?",
                                reply="Yep, I do cycle home.", ollama=client, model="m")
            self.assertEqual(result.reason, "partial_answer")
            self.assertEqual(client.calls, [])
        for reply in ("Yes.", "I cycle home to enjoy the scenery.",
                      "No, I cycle home to save money.", "I cycle home only on weekdays."):
            client = _FakeOllama(_json("UNCLEAR"))
            adjudicate(belief="Ren cycles home to enjoy the scenery",
                       question="Do you cycle home to enjoy the scenery?",
                       reply=reply, ollama=client, model="m")
            self.assertEqual(len(client.calls), 1)

    def test_reported_words_alone_cannot_confirm_after_subject_change(self):
        for text in ('My friend said "Walking gives me thinking time."',
                     "Ren said, “Walking gives me thinking time.”",
                     "> Walking gives me thinking time."):
            result, client = _run(_json("CONFIRM"), reply=text, question="")
            self.assertEqual(result.reason, "off_subject")
            self.assertFalse(client.calls)

    def test_selector_must_quote_the_speaker_even_in_a_mixed_answer(self):
        friend = "I use walking as thinking time."
        own = "Walking never gives me thinking time."
        body = f'My sister said "{friend}" {own}'
        for quote, expected in ((friend, UNCLEAR), (own, DENY)):
            answer = json.dumps(dict(verdict="DENY", evidence=quote))
            result, _ = _run(answer, reply=body, question="")
            self.assertEqual(result.verdict, expected)

    def test_limit_is_judged_with_the_ask_and_still_needs_a_literal_receipt(self):
        quote = "Only when I'm on call."
        reply = quote + " My sister found her cat!"
        result, client = _run(json.dumps({"evidence": quote, "verdict": "CORRECT"}), reply)
        self.assertIn("frequency limit", client.calls[0][0]["content"])
        self.assertEqual((result.verdict, result.evidence), (CORRECT, quote))
        result, _ = _run(json.dumps({"evidence": "every week", "verdict": "CORRECT"}), reply)
        self.assertFalse(result.settles)

    def test_direct_and_volunteered_replies_name_the_actual_speaker(self):
        for question in ("Does walking help you think?", ""):
            _, client = _run(_json("CONFIRM"), "Walking is my thinking time.",
                             question=question, speaker="Mira\nRose")
            prompt = client.calls[0][-1]["content"]
            self.assertIn("Mira Rose: Walking is my thinking time.", prompt)
            self.assertNotIn("Mira\nRose", prompt)

    def test_correct_carries_the_better_wording(self) -> None:
        verdict, _ = _run(
            _json("CORRECT", restated="he walks to stop thinking"),
            reply="not quite -- it's more that it shuts my head up",
        )
        self.assertEqual(verdict.verdict, CORRECT)
        self.assertEqual(verdict.restated, "he walks to stop thinking")

    def test_bare_agreement_cannot_answer_a_request_for_a_reason_or_choice(self):
        for question in ("What feels different when you walk?",
                         "Is it the walking or the quiet that helps?"):
            with self.subTest(question=question):
                verdict, client = _run(_json("CONFIRM"), reply="Yeah.", question=question)
                self.assertEqual(verdict.verdict, UNCLEAR)
                self.assertFalse(client.calls)

    def test_correction_needs_words_for_the_new_reading(self):
        verdict, _ = _run(_json("CORRECT"), reply="Not quite.")
        self.assertFalse(verdict.settles)

    def test_deny(self) -> None:
        verdict, _ = _run(_json("DENY"), reply="no, I just like being outside")
        self.assertEqual(verdict.verdict, DENY)
        self.assertTrue(verdict.settles)

    def test_unclear_does_not_settle_anything(self) -> None:
        verdict, _ = _run(_json("UNCLEAR"), reply="ha, maybe? who knows")
        self.assertEqual(verdict.verdict, UNCLEAR)
        self.assertFalse(verdict.settles)

    def test_the_verdict_is_case_insensitive(self) -> None:
        verdict, _ = _run('{"verdict": "confirm", "reason": ""}')
        self.assertEqual(verdict.verdict, CONFIRM)


class FailurePathTests(unittest.TestCase):
    """Every way the call can go wrong has to land on UNCLEAR.

    Not merely "not crash": landing on CONFIRM would cement a belief on
    the strength of a parse error, and landing on DENY would punish one.
    """

    def test_unparseable_output(self) -> None:
        verdict, _ = _run("I think he probably does, yes!")
        self.assertEqual(verdict.verdict, UNCLEAR)
        self.assertEqual(verdict.reason, "unparsed")
        self.assertTrue(verdict.used_llm)

    def test_an_unknown_verdict_word(self) -> None:
        verdict, _ = _run(_json("PROBABLY"))
        self.assertEqual(verdict.verdict, UNCLEAR)

    def test_empty_output(self) -> None:
        verdict, _ = _run("")
        self.assertEqual(verdict.verdict, UNCLEAR)

    def test_the_call_raising(self) -> None:
        ollama = _RaisingOllama()
        verdict = adjudicate(
            belief=_BELIEF, reply="yeah", question="Does walking help you think?",
            ollama=ollama, model="m",
        )
        self.assertEqual(verdict.verdict, UNCLEAR)
        self.assertEqual(ollama.calls, 1)

    def test_no_client_at_all(self) -> None:
        verdict = adjudicate(
            belief=_BELIEF, reply="yeah", question="Does walking help you think?",
            ollama=None, model="m",
        )
        self.assertEqual(verdict.verdict, UNCLEAR)
        self.assertEqual(verdict.reason, "no_client")
        self.assertFalse(verdict.used_llm)

    def test_an_empty_reply_is_not_an_answer(self) -> None:
        ollama = _FakeOllama(_json("CONFIRM"))
        verdict = adjudicate(
            belief=_BELIEF, reply="   ", ollama=ollama, model="m",
        )
        self.assertEqual(verdict.verdict, UNCLEAR)
        self.assertEqual(ollama.calls, [])


class ConfirmRequiresTheModelTests(unittest.TestCase):
    """The mutation check the plan asks for.

    If someone later "optimises" the confirm path into a heuristic --
    a lexical yes-word match, or reading ``classify_pair``'s ``no`` as
    agreement -- these fail. A confirm must trace back to the model
    saying so.
    """

    def test_a_bare_yes_without_the_model_is_not_a_confirm(self) -> None:
        verdict = adjudicate(
            belief=_BELIEF, reply="yes", ollama=None, model="m",
        )
        self.assertNotEqual(verdict.verdict, CONFIRM)

    def test_no_confirm_is_reachable_without_an_llm_call(self) -> None:
        for reply in ("yes", "yeah totally", "mm-hm", "correct", "true"):
            with self.subTest(reply=reply):
                verdict = adjudicate(
                    belief=_BELIEF, reply=reply, ollama=None, model="",
                )
                self.assertFalse(verdict.used_llm)
                self.assertEqual(verdict.verdict, UNCLEAR)

    def test_the_belief_and_reply_both_reach_the_prompt(self) -> None:
        # A guard against a refactor that drops one of the two halves and
        # leaves the model guessing from context it does not have.
        _, ollama = _run(_json("CONFIRM"), reply="yeah, every morning")
        content = ollama.calls[0][-1]["content"]
        self.assertIn(_BELIEF, content)
        self.assertIn("yeah, every morning", content)


class OppositionGuardTests(unittest.TestCase):
    """``classify_pair`` is a one-way veto, never a confirm signal."""

    def test_a_confirm_is_downgraded_on_definite_opposition(self) -> None:
        # "never" against "always" is a negation flip, which the F5
        # heuristics call ``definite``. Whatever the model said, this
        # pairing is not an agreement.
        ollama = _FakeOllama(_json("CONFIRM"))
        verdict = adjudicate(
            belief="Jacob always walks to think",
            reply="Jacob never walks to think",
            ollama=ollama,
            model="m",
        )
        self.assertEqual(verdict.verdict, UNCLEAR)
        self.assertEqual(verdict.reason, "opposed_confirm")

    def test_the_guard_does_not_touch_a_deny(self) -> None:
        ollama = _FakeOllama(_json("DENY"))
        verdict = adjudicate(
            belief="Jacob always walks to think",
            reply="Jacob never walks to think",
            ollama=ollama,
            model="m",
        )
        self.assertEqual(verdict.verdict, DENY)

    def test_absence_of_opposition_never_creates_a_confirm(self) -> None:
        # ``classify_pair`` returns ``no`` here -- meaning "found no
        # opposition", which is not agreement. The model's UNCLEAR must
        # survive it.
        ollama = _FakeOllama(_json("UNCLEAR"))
        verdict = adjudicate(
            belief=_BELIEF,
            reply="anyway, did you see the game last night",
            ollama=ollama,
            model="m",
        )
        self.assertEqual(verdict.verdict, UNCLEAR)


class EchoGateTests(unittest.TestCase):
    def test_unrelated_short_reply_is_not_passive_evidence(self) -> None:
        for reply in ("You are wonderful, let's start another episode.", "yes, definitely"):
            verdict, model = _run(_json("CONFIRM"), reply=reply, question="")
            self.assertEqual(verdict.reason, "off_subject")
            self.assertFalse(model.calls)

    def test_the_actual_question_reaches_the_judge(self) -> None:
        _, model = _run(_json("CONFIRM"), question="Does walking help you think?")
        self.assertIn("Does walking help you think?", model.calls[0][-1]["content"])
        self.assertIn("DIRECT ANSWER", model.calls[0][-1]["content"])

    def test_invented_or_missing_evidence_cannot_settle(self) -> None:
        for evidence in ("", "an assertion the user never made"):
            verdict, _ = _run(json.dumps({"verdict": "CONFIRM", "evidence": evidence}))
            self.assertEqual(verdict.reason, "unsupported_evidence")
            self.assertFalse(verdict.settles)

    def test_a_short_answer_requires_a_question(self) -> None:
        # The whole point: "yeah, kind of" shares no content words with
        # the belief, so a lexical gate would drop exactly the answers
        # this loop exists to read.
        self.assertFalse(looks_like_an_answer(_BELIEF, "yeah, kind of"))
        self.assertTrue(looks_like_an_answer(
            _BELIEF, "yeah, kind of", question="Does walking help you think?",
        ))

    def test_an_unrelated_yes_inside_a_topical_reply_is_not_independent_evidence(self):
        body = "Yes. Walking and thinking are the subjects of the book on the counter."
        verdict, model = _run(json.dumps({"verdict": "CONFIRM", "evidence": "Yes."}),
                              reply=body, question="")
        self.assertTrue(model.calls)
        self.assertEqual(verdict.reason, "unsupported_evidence")

    def test_a_long_unrelated_reply_is_gated_out(self) -> None:
        essay = (
            "So the deployment finally went through last night after we "
            "rebuilt the container image, although the migration needed "
            "another pass before the staging database would accept it."
        )
        self.assertFalse(looks_like_an_answer(_BELIEF, essay))

    def test_a_paraphrase_of_the_question_also_counts(self) -> None:
        # H7: she asked in her own words; he answered *that*, not the
        # stored label. Gating on the label alone dropped real answers.
        essay = (
            "The mood I am in when I sit down at the keyboard decides "
            "the commits far more than any milestone on the board, and "
            "I have stopped pretending otherwise after the last sprint."
        )
        question = (
            "when you commit, is it more about the mood you are in "
            "than the milestone"
        )
        self.assertFalse(looks_like_an_answer(_BELIEF, essay))
        self.assertTrue(
            looks_like_an_answer(_BELIEF, essay, question=question)
        )

    def test_a_long_on_subject_reply_passes(self) -> None:
        reply = (
            "Honestly the walking thing is real -- I do most of my actual "
            "thinking on the way to the shops rather than at my desk, "
            "which took me embarrassingly long to notice about myself."
        )
        self.assertTrue(looks_like_an_answer(_BELIEF, reply))

    def test_the_gate_saves_the_call(self) -> None:
        ollama = _FakeOllama(_json("CONFIRM"))
        verdict = adjudicate(
            belief=_BELIEF,
            reply=(
                "So the deployment finally went through last night after "
                "we rebuilt the container image and re-ran the migration."
            ),
            ollama=ollama,
            model="m",
        )
        self.assertEqual(verdict.verdict, UNCLEAR)
        self.assertEqual(verdict.reason, "off_subject")
        self.assertEqual(ollama.calls, [])

    def test_cosine_rescues_a_long_paraphrase(self) -> None:
        # Same vector, no shared words: the semantic half of the gate is
        # what stops a well-paraphrased answer being discarded.
        vec = np.asarray([1.0, 0.0], dtype=np.float32)
        essay = (
            "Completely -- the pavement is where anything resembling a "
            "coherent plan tends to assemble itself, unhelpfully far from "
            "any means of writing it down before it evaporates again."
        )
        self.assertFalse(looks_like_an_answer(_BELIEF, essay))
        self.assertTrue(
            looks_like_an_answer(
                _BELIEF, essay, belief_vec=vec, reply_vec=vec,
            )
        )

    def test_an_empty_belief_settles_nothing(self) -> None:
        # The gate itself passes a short reply before it ever looks at
        # the belief; ``adjudicate`` is where a target with no text is
        # refused, since there is nothing for a verdict to be *about*.
        ollama = _FakeOllama(_json("CONFIRM"))
        verdict = adjudicate(
            belief="  ", reply="yes", ollama=ollama, model="m",
        )
        self.assertEqual(verdict.verdict, UNCLEAR)
        self.assertEqual(ollama.calls, [])


if __name__ == "__main__":  # pragma: no cover
    unittest.main()
