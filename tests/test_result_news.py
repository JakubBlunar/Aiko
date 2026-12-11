"""Support for a result is distinct from support for the steps around it."""
import pytest

from app.core.conversation.result_news import announcement_reaction, news_line, stated_plan


@pytest.mark.parametrize(("draft", "other", "expected"), [
    ("That's wonderful! You must be in the audience.", "Your voice sounds lovely.",
     "That's wonderful!"),
    ("You must be listening.", "Oh, nice!", "Oh, nice!"),
    ("How do you feel about that?", "Are you listening?", "How do you feel about that?"),
    ("We should join them.", "Proud of your commitment.", "The reading is on!"),
    ("So glad the reading is on!", "We can hear it.", "So glad the reading is on!"),
])
def test_bare_announcement_can_keep_an_authored_reaction_without_a_scene(draft, other, expected):
    update = "Separately, the reading is on!"
    assert announcement_reaction({"reply": draft, "alternative": other}, [], update) == expected


def test_comparison_needs_an_action_and_stays_imagined():
    report = "The exhibit is confirmed! I just framed that sketch for my first show."
    drafts = {"reply": "Lovely!", "image": "a little window into winter"}
    assert announcement_reaction(drafts, [], report) == "Like a little window into winter."
    assert announcement_reaction(drafts, [], "The exhibit is confirmed!") == "Lovely!"
    recent = [{"role": "assistant", "content": "Like a pocket-sized sun."}]
    assert announcement_reaction(drafts, recent, report) == "Lovely!"
    for image in (None, "my first exhibition", "I remember framing that"):
        assert announcement_reaction({**drafts, "image": image}, [], report) == "Lovely!"


def test_a_question_about_the_news_can_stand_without_an_assumption_or_a_repeat():
    question = "How did you hear the news?"
    drafts = {"reply": question + " Was the audience loud?"}
    update = "Separately, the reading is on!"
    assert announcement_reaction(drafts, [], update) == question
    recent = [{"role": "assistant", "content": question}]
    assert announcement_reaction({**drafts, "alternative": "Lovely!"}, recent, update) == "Lovely!"


def test_recent_cheer_can_give_way_to_the_question_aiko_actually_wrote():
    recent = [{"role": "assistant", "content": "That's awesome news!"}]
    question = "How did you find out about the confirmation?"
    drafts = {"reply": "That's awesome news! Your solo must have gone well.",
              "alternative": question}
    assert announcement_reaction(drafts, recent, "The reading is confirmed!") == question


def test_explicit_connection_can_be_reacted_to_in_the_persons_own_terms():
    update = "The exhibit is confirmed! I just framed that sketch for my first show."
    drafts = {"reply": "I love that you just framed that sketch for your first show!",
              "alternative": "Your opening speech was great."}
    assert announcement_reaction(drafts, [], update) == (
        "I love that you just framed that sketch for your first show!")


@pytest.mark.parametrize(("draft", "report", "keep"), [
    ("We did it together!", "We won the final!", False),
    ("A win for us!", "Jo and I won the final!", False),
    ("A win for us!", "We won! I wanted to share this with you.", False),
    ("Our design won!", "You and I made the design together. It won!", True),
    ("You two did it!", "We won the final!", True),
    ("So happy you're both in it!", "We made it together.", False),
    ("So happy you're both in it!", "We were both in the clip.", True),
    ("You look great in it!", "I posed for it.", False),
    ("You look great in it!", "I think I look great in it.", False),
    ("You look great in it!", "I look great in it.", True),
    ("You look great in it!", "I might look great in it.", False),
])
def test_result_does_not_make_the_listener_a_participant_or_witness(draft, report, keep):
    lines = {"reply": draft, "alternative": "So happy for you!"}
    history = [{"role": "assistant", "content": "Wow! You and I did it! You look great in blue!"}]
    assert news_line(lines, history, report) == lines["reply" if keep else "alternative"]


@pytest.mark.parametrize(("opening", "keep"), [
    ("A postcard? I love that!", True),
    ("That's wonderful! A postcard? I love that!", True),
    ("A card? I love that!", False),
    ("A postcard?", False),
    ("A postcard? Who sent it?", False),
    ("A postcard? All your hard work paid off!", False),
])
def test_short_echo_needs_a_source_and_a_complete_reaction(opening, keep):
    lines = {"reply": opening, "alternative": "So happy for you!", "noticed": "a postcard"}
    report = "They chose my design! I drew it on a postcard. I'm thrilled!"
    assert news_line(lines, [], report) == lines["reply" if keep else "alternative"]
    prior = [{"role": "user", "content": "I drew my design on a postcard."}]
    assert news_line(lines, prior, "They chose my design! I'm thrilled!") == (
        lines["reply" if keep else "alternative"])
    for role, detail in (("assistant", "I drew my design on a postcard."),
                         ("user", "I drew my map on a postcard."),
                         ("user", "Maybe I'll draw the design on a postcard.")):
        assert news_line(lines, [{"role": role, "content": detail}],
                         "They chose my design! I'm thrilled!") == lines["alternative"]


def test_reported_feedback_can_be_embedded_in_a_reaction():
    lines = {"reply": "The fact that they loved the colors delights me!",
             "alternative": "So happy for you!"}
    assert news_line(lines, [], "They loved the colors.") == lines["reply"]
    assert news_line(lines, [], "They picked mine.") == lines["alternative"]


def test_condensed_echo_keeps_the_subject_relation_and_certainty():
    lines = {"reply": "A portrait in a locket? I love that!", "alternative": "So happy!"}
    for detail, keep in (("I put it in a locket.", True), ("I put it beside a locket.", False),
                         ("I might put it in a locket.", False), ("I put it in a frame.", False),
                         ("I put a flower in a locket.", False)):
        report = f"They picked my portrait! {detail} I'm happy!"
        assert news_line(lines, [], report) == lines["reply" if keep else "alternative"]


@pytest.mark.parametrize("line", [
    "All your hard work paid off!",
    "You've been working toward this for ages.",
    "You've been working so hard on this.",
    "Those late nights were worth it!",
    "I can see how much work you put in.",
    "You really went all out!",
    "Getting picked takes some real hustle!",
    "Getting that yes must have taken some serious convincing.",
    "Now you can move in!",
    "You'll love it there!",
    "The results are going to look great!",
    "It's all ready for you!",
    "When you collect the keys, who will go with you?",
])
def test_result_does_not_supply_the_backstory_or_the_next_step(line):
    alternative = "So happy for you!"
    history = [{"role": "assistant", "content": "So happy for you!"}]
    assert news_line({"reply": line, "alternative": alternative}, history,
                     "My application was accepted! I'm delighted!") == alternative


@pytest.mark.parametrize(("evidence", "supported"), [
    ("I worked hard on my entry.", True),
    ("I worked really hard on my entry.", True),
    ("I've been working so hard on my entry.", True),
    ("I never worked hard on my entry.", False),
    ("It came easily to me.", False),
    ("They worked hard on the event.", False),
    ("I wonder if they worked hard on their entries.", False),
])
def test_effort_needs_the_speakers_own_account(evidence, supported):
    lines = {"reply": "I love hearing that your hard work was recognized!",
             "alternative": "I'm delighted for you!"}
    for history, report in (([], evidence), ([{"role": "user", "content": evidence}], "")):
        selected = news_line(lines, history, report + " They chose my entry! I'm thrilled!")
        assert selected == lines["reply" if supported else "alternative"]
    assert news_line(lines, [{"role": "assistant", "content": evidence}]) == lines["alternative"]


@pytest.mark.parametrize(("evidence", "supported"), [
    ("I'll collect the keys on Friday.", True),
    ("I might collect the keys on Friday.", False),
    ("I'll collect the keys on Monday.", False),
    ("I won't collect the keys on Friday.", False),
    ("I'll call them to ask if I can collect the keys on Friday.", False),
    ("She'll collect the keys on Friday.", False),
])
def test_next_step_keeps_the_action_actor_and_certainty(evidence, supported):
    lines = {"reply": "And you'll collect the keys on Friday!", "alternative": "I'm delighted!"}
    assert news_line(lines, [], evidence) == lines["reply" if supported else "alternative"]


def test_only_a_declared_plan_can_invite_an_echo():
    assert stated_plan("I got in! I'll collect my pass next week. I'm delighted!")
    assert stated_plan("I plan to call tomorrow.")
    for words in ("Maybe I'll go.", "I'll go if I can.", "She'll go.", "I might go.",
                  "Do you think I'll go?", "I won't go.", "I already went."):
        assert not stated_plan(words)


def test_effort_and_duration_are_separate():
    lines = {"reply": "Six months of hard work paid off!", "alternative": "So happy for you!"}
    for duration in ("six months", "six weeks"):
        report = f"I worked hard on my entry for {duration}."
        assert news_line(lines, [], report) == lines[
            "reply" if duration == "six months" else "alternative"]


def test_possible_next_step_stays_open_even_without_a_future_verb():
    report = "The proposal was accepted! I might collect the keys on Friday. I'm thrilled!"
    safe = "Great news about your proposal!"
    for line in ("Getting the keys on Friday is a big deal!", "Friday it is!"):
        assert news_line({"reply": line, "alternative": safe}, [], report) == safe
    tentative = "And maybe the keys on Friday!"
    assert news_line({"reply": tentative, "alternative": safe}, [], report) == tentative


def test_two_guesses_can_still_leave_a_complete_celebration():
    lines = {"reply": "That's incredible! All your hard work paid off.",
             "alternative": "You'll love it there!"}
    assert news_line(lines, [], "My entry was accepted!") == "That's incredible!"


def test_unrelated_effort_and_a_reconsidered_plan_do_not_carry_over():
    history = [{"role": "user", "content": "I worked hard on my essay. I'll take the train."}]
    lines = {"reply": "All that hard work paid off!", "alternative": "So happy for you!"}
    assert news_line(lines, history, "They picked my sketch!") == lines["alternative"]
    # "This" on a separate turn could refer to a different project.
    vague = [{"role": "user", "content": "I've been working so hard on this."}]
    assert news_line(lines, vague, "They picked my sketch!") == lines["alternative"]
    assert news_line(lines, [], "They picked my sketch! I've been working so hard on this.") == (
        lines["reply"])
    lines["reply"] = "You'll take the train!"
    assert news_line(lines, history, "I might take the train.") == lines["alternative"]
