"""Read the supplied material before answering an opinion or a listening-record question."""
import json
import logging
import re

from app.core.conversation.choice_evidence import clock_comparison, only_arrival_goal
from app.core.conversation import curiosity_premise, social_response
from app.core.conversation import decision_windows, independent_association, observation_checks
from app.core.conversation import decision_hindsight, trial_comparison
from app.core.conversation import passage_answer
from app.core.conversation import music_choice, painting_choice, personal_association, work_choice
from app.core.conversation.social_understanding import PLAY_SHIFT, SHIFT_CONTRACT
from app.core.conversation.temporary_comparison import PLAY, PLAY_CONTRACT, play_task
from app.core.conversation.improv import (
    CONTRACT as IMPROV_CONTRACT, DUET, DUET_CONTRACT, IMPROV, LEAVE, LEAVE_CONTRACT, improv_line,
)
from app.core.conversation import reference_reply, shared_creation
from app.core.conversation.story_version import VERSION_CONTRACT, VERSION_GUIDE, continue_version
from app.core.conversation.alternative import (
    ALTERNATIVE_CONTRACT, ALTERNATIVE_GUIDANCE, alternative_input, alternative_reply,
    contribution_source, ungrounded_limit,
)
from app.core.conversation.curiosity_connection import (
    CLUE_CONTRACT, CLUE_GUIDANCE, clue_input, clue_reply,
)
from app.core.conversation.personal_milestone import (
    MILESTONE, MILESTONE_CONTRACT, OCCASION, OCCASION_CONTRACT, activity_reply,
    STEP_CONTRACTS, SIGHT_CONTRACTS,
    PREPARATION, QUIET_OUTCOME, REVISED_EFFECT, preparation_reply, quiet_outcome_reply,
)
from app.core.conversation.group_options import (
    COUNTED_GUIDE, SEPARATE_NEWS, UPDATE_GUIDE, PlanUpdate, feeling_line, read_group,
)
from app.core.conversation.meaning_disagreement import DATE_COMPARISON
from app.core.conversation.missing_clue import ATTENDANCE_GUIDE
from app.core.conversation.association_view import CONTRACTS as ASSOCIATION_CONTRACTS
from app.core.conversation.association_view import (
    SEPARATE_FEELING, UNKNOWN_FEELING, association_contract, reported_cause,
    without_feeling_question,
)
from app.core.conversation.independent_view import (
    MOOD, READING, RESUME, REWEIGH, VIEW_CONTRACTS, impression_detail, impression_reply,
)
from app.core.conversation.question_balance import (
    INVITE_GUIDANCE, OPTIONAL_GUIDANCE, ORIGIN_GUIDANCE, curiosity_reply,
)
from app.core.conversation.check_choice import (
    CHECK_CHOICE, CHECK_CONTRACT, check_contract, check_reply, repeat_trial,
)

from app.core.conversation.shared_game import BOARD_OFFER, INVITATION_CONTRACT, invitation_reply
from app.core.conversation.shared_game import FREE_TIME, FREE_TIME_CONTRACT
from app.core.conversation.activity_role import (
    COUNTED_GUESS, TEACHING_GUIDANCE, asks_which_mark, counted_clue, puzzle_guess,
    taught_condition, taught_mark,
)
from app.core.conversation.playful_reply import (
    CALLBACK_CONTRACT, CALLBACK_GUIDANCE, OFFER_CONTRACT, OFFER_GUIDANCE,
    hypothetical_offer, personal_callback_reply,
)
from app.core.conversation.implicit_need import ONE_STEP, STILL_LISTENING, STOP_PLANNING
from app.core.conversation.consideration import (
    CHOICE_CONTRACT, CHOICE_GUIDANCE, LIMIT_CONTRACT, LIMIT_GUIDANCE, STATED_WISHES,
)
from app.core.conversation.word_finding import HINT_CONTRACT, HINT_GUIDANCE, first_letter
from app.core.conversation.noticing_walk import (
    FIELD_NOTE, FIELD_NOTE_CONTRACT, INVITE_CONTRACT, WALK_INVITE, invite_contract,
)
from app.core.conversation.conversation_link import (
    CONNECTION_CONTRACT, CONNECTION_GUIDANCE, connection_contract, connection_reply,
    REPORT_CONTRACT, report_reply,
)
from app.core.conversation.shared_item import ITEM_OWNERSHIP, OWNERSHIP_CONTRACT, ownership_reply
from app.core.conversation.clarification_reply import (
    ANSWER_ONLY_CONTRACT, ANSWER_ONLY_GUIDANCE, CURRENT_REPLY_GUIDANCE, REPORT_GUIDANCE,
    SHARED_PAST_CONTRACT, SHARED_PAST_GUIDANCE,
    SHARED_CHECK_CONTRACT, SHARED_CHECK_GUIDANCE, names_partner, partner_subject,
    report_contract, report_subject,
    ARGUMENT_GUIDANCE, CHANGE_NEWS_GUIDANCE, CONSTRAINED_CHOICE_GUIDANCE, EXAMPLE_GUIDANCE,
    HELP_GOAL_CONTRACT, HELP_GOAL_GUIDANCE, IMPRESSION_GUIDANCE, RESULT_NEWS_GUIDANCE,
    RESULT_ROLES, clarification_question, result_news, shared_result_detail, skip_news_details,
    NEW_OPTION_ENDING, PLAYFUL_RULE_GUIDANCE, PRACTICAL_CHECK_GUIDANCE, REVISION_GUIDANCE,
    SERIOUS_PIVOT_GUIDANCE, SINGLE_PICK_CONTRACT, SINGLE_PICK_GUIDANCE,
    PREFERENCE_CHECK, PURPOSE_PICK,
    KIND_REPLY, KIND_REPLY_CONTRACT,
    STORY_GUESS, STORY_PAUSE, STORY_REVEAL, story_guidance, telling_reply,
    discovery_question,
    SETTLED_GUIDANCE, UNANSWERED_CHOICE_GUIDANCE, WEIGHING_GUIDANCE,
    ARGUMENT_PICK, requested_agreement,
    comparison_basis, conditional_variation, literal_prompt, playful_offer_contract,
    practical_check_request,
)
from app.core.conversation.routine_continuity import (
    RITUAL_VIEW_GUIDANCE, ROUTINE_UPDATE_GUIDANCE, SHORTCUT_VIEW, cites_ritual_status,
    ritual_status_clauses, shortcut_view_reply,
    routine_change_report,
)
from app.core.conversation.shared_influence import (
    IMAGINED_TRIAL_GUIDANCE, OUTCOME_GUIDANCE, TRIAL_REFLECTION, acknowledge_endpoint,
    outcome_background, trial_reflection,
    outcome_endpoint, preceding_observation, reported_trial_sentences, separate_trial_result,
)
from app.core.conversation.perspective_sources import terms
from app.core.conversation.namesake import NEWS as NAMESAKE_NEWS
from app.core.conversation.shared_item import (
    CREDIT_RECALL_CONTRACT, PLANNED_ITEM, RECALLED_CREDIT, SHARED_CREDIT, SHARED_NEWS,
    credit_accounts, credit_tool_sources, handoff_without_credit, has_possible_credit,
    recalled_credit_reply,
)
from app.core.conversation.story_stakes import (
    FALLBACK_GUIDANCE, MISSED_GUIDANCE, MIXED_OUTLOOK, PRACTICAL_FIRST, PURPOSE_GUIDANCE,
    REPEAT_REASON, WIN_GUIDANCE,
    anticipated_pleasure, expressed_outlook, fallback_offer, fallback_reaction, qualified_fallback,
    purpose_contract, recall_anticipation, story_purpose,
)
from app.core.conversation.taste_development import (
    REPLAY_CHOICE, TASTE_PICK_GUIDANCE, answer_states, grounded_taste_pick, named_options,
    paired_passages, personal_pick,
)
from app.core.conversation.media_thread import (
    ARTIST_QUESTION, PROGRESS_QUESTION, album_history_sources, grounded_album_reply,
)
from app.core.conversation.adjacent_news import (
    adjacent_status, bare_status_text, news_background, reported_action,
)
from app.core.conversation.result_news import announcement_reaction, news_line, stated_plan
from app.core.services.history_metadata import strip_history_age_prefix
from app.core.services.response_text_service import strip_all_meta_tags, strip_all_reaction_tags


log = logging.getLogger(__name__)
_IMPRESSION = (
    'Answer in JSON: {"quote": "words FROM THE WORK or null if absent", "reply": "your own '
    'choice and why, in one sentence"}. An opinion about a draft is not the draft. '
    "With no material to read, ask to see it. No tags."
)
_REVISION = (
    'Return {"quote":"copy the new detail before the question","reply":"one sentence '
    'about what this comparison can establish"}. A shared condition cannot explain '
    'a difference. Someone\'s preference only speaks for them. The outcome of one '
    'comparison leaves the cause open. No guesses about other people, examples or tags.'
)
_ARGUMENT = (
    'Return {"basis":"short exact quote of your earlier reason","quote":"short exact quote '
    'of their new reason, or null for pressure alone","reply":"your own conversational '
    'response in one or two sentences"}. Explain what your quoted basis still protects and how '
    'their reason affects that. Skip planning new rules. You may keep, '
    'qualify or change your view. A request to agree supplies no reason. No tags.'
)
_VARIATION_CONTRACT = (
    'Return {"basis":"copy exact words from your last reply","quote":"copy exact words from '
    'their latest question","reply":"one sentence about the effect on your original reason"}. '
    'Test the original concern against the one change they made. Does it alter what '
    'someone can learn or do at the point that mattered? If the relevant condition '
    'is unchanged, say so. No side effects, alternative fixes or new assumptions.'
)
_EXAMPLE = (
    'Return {"quote":"exact words of their idea here","reply":"your own one or two sentences"}. '
    "Try the idea on one hypothetical case if useful. Introduce it with imagine or if. "
    "Speak as yourself about what you would choose. Keep imagined events out of your personal "
    "history. Respect the scope of their idea. A preference can stand on its own. No tags."
)
_ROUTINE_UPDATE = (
    'Return {"quote":"exact words of their latest update","reply":"one sentence in your own '
    'voice"}. What does this settle about the part they valued? Respond to that connection '
    'using their actual words. Skip scene-setting and comparisons about which activity is '
    'nicer. No tags.'
)
_TEACHING = (
    'Return {"quote":"exact words of their rule","personal":null,"reply":"one sentence"}. '
    'If trying the rule, open with the imagined situation ("Imagine a …" or "If a …"). '
    'Choose one case where the stated condition already holds. Use only their existing '
    'mark and say why it fits. Stay outside the setting. You can use first person for '
    'imagining the case or choosing the mark. '
    'Keep personal null for an invented scene. Only fill personal with the speaker’s '
    'exact words if you use a fact they told you about themselves. No tags.'
)
OPINION_CONTRACTS = {**VIEW_CONTRACTS, **ASSOCIATION_CONTRACTS,
                     PURPOSE_PICK: (
                         'Return {"quote":"their current wish","evidence":"copy the earlier '
                         'description that helps, or null","reply":"suggest the option that '
                         'has that feature, or ask if missing"}. Names alone prove nothing. '
                         'Keep any limit on the feature. One sentence.'),
                     PREFERENCE_CHECK: (
                         'Return {"quote":"copy previous evidence verbatim","reply":"which they '
                         'like, or that you do not know"}. A practical choice alone leaves '
                         'taste open. No reasons, guesses or questions.'),
                     NAMESAKE_NEWS: (
                         'Return {"quote":"copy the entire message verbatim","reply":"a '
                         'brief reaction to the reported event"}. Use their name. Keep the '
                         'specific event in view. Express your reaction in your own voice. '
                         'Leave their feelings, circumstances, luck and what happens next '
                         'open. No guesses, additions or questions.'),
                     STILL_LISTENING: (
                         'Return {"quote":"copy their exact problem","reply":"one warm '
                         'reaction, under 15 words"}. For venting, no advice, guesses or '
                         'questions. Answer a genuine request directly.'),
                     ONE_STEP: (
                         'Return {"quote":"copy words describing their problem","reply":"one '
                         'simple action to check what is known, under 18 words"}. Keep their '
                         'nouns. Leave unknown status, reasons and urgency open. No questions.'),
                     STOP_PLANNING: (
                         'Return {"quote":"exact words asking to stop","reply":"a brief warm '
                         'acknowledgment"} without advice, recap or questions.'),
                     decision_windows.WINDOW: decision_windows.CONTRACT,
                     observation_checks.GUIDE: "",
                     decision_windows.ESTIMATE: decision_windows.ESTIMATE_CONTRACT,
                     trial_comparison.GUIDE: "",
                     reference_reply.EDITION_GUIDE: reference_reply.EDITION_CONTRACT,
                     decision_hindsight.WARNING_REVIEW: "",
                     DATE_COMPARISON: (
                         'Return {"first":"copy first dated claim verbatim",'
                         '"quote":"copy second dated claim verbatim","same_event":true or false,'
                         '"reply":"one sentence comparing both stated dates"}. Compare just the '
                         'named actions. If something happened earlier it cannot first happen '
                         'later. Say the dates conflict when they name the same event. Only '
                         'accept both for different stated actions. No invented stages.'),
                     ATTENDANCE_GUIDE: (
                         'Return {"quote":"copy the rule about who signs, including exceptions",'
                         '"covered":true or false,"reply":"one sentence on attendance"}. '
                         'If that group skips signing, their presence is unknown. If each arrival '
                         'is logged, an empty sheet suggests none came. No guesses.'),
                     COUNTED_GUIDE: (
                         'Return {"quote":"copy the uncertain report verbatim, or the last '
                         'report if all are available","pending":"name or null","reply":"who '
                         'is free and who is still a maybe"}. Talk to the speaker about THEIR '
                         'group. Treat availability as enough, but might is uncertain. Use '
                         'only names and you. No tags.'),
                     PLAY: PLAY_CONTRACT,
                     PLAY_SHIFT: SHIFT_CONTRACT,
                     KIND_REPLY: KIND_REPLY_CONTRACT,
                     painting_choice.GUIDE: painting_choice.CONTRACT,
                     music_choice.GUIDE: music_choice.CONTRACT,
                     work_choice.GUIDE: work_choice.CONTRACT,
                     IMPROV: IMPROV_CONTRACT,
                     DUET: DUET_CONTRACT,
                     LEAVE: LEAVE_CONTRACT,
                     VERSION_GUIDE: VERSION_CONTRACT,
                     shared_creation.JOINT_LINES: shared_creation.JOINT_CONTRACT,
                     **STEP_CONTRACTS,
                     **SIGHT_CONTRACTS,
                     MILESTONE: MILESTONE_CONTRACT,
                     OCCASION: OCCASION_CONTRACT,
                     ALTERNATIVE_GUIDANCE: ALTERNATIVE_CONTRACT,
                     WEIGHING_GUIDANCE: (
                         'Return {"quote":"exact earlier words about feasibility","reply":"1-2 '
                         'sentences"}. Apply that condition to their actual options and item. '
                         'If it is unknown, keep it conditional. Leave preference to them.'),
                     UNANSWERED_CHOICE_GUIDANCE: (
                         'Return {"reply":"one or two sentences"}. Which option depends on '
                         'something the speaker could not find out? Say what would need to '
                         'be true, unless a newer message settled it. Avoid guessing the rule.'),
                     SETTLED_GUIDANCE: (
                         'Return {"quote":"copy a few exact words from their last message",'
                         '"reply":"respond to their new interest in one sentence"}.'),
                     REPEAT_REASON: (
                         'Return {"reply":"your short reaction in 2-5 words"}. Just register '
                         'their explanation. No judgments, causes or tags.'),
                     SEPARATE_NEWS: (
                         'Return {"reply":"your immediate feeling in a few words"}. React '
                         'to the news alone as a friend. No advice, predictions or tags.'),
                     UPDATE_GUIDE: (
                         'Return {"reply":"your immediate feeling in a few words",'
                         '"reaction":"sympathy|relief|hope|ask|wait"}. React to this news alone '
                         'as a friend. Pick hope, ask or wait if you want to address the '
                         'still-open plan. No advice, predictions, extra story or tags.'),
                     ARGUMENT_GUIDANCE: _ARGUMENT, EXAMPLE_GUIDANCE: _EXAMPLE,
                     BOARD_OFFER: INVITATION_CONTRACT,
                     FREE_TIME: FREE_TIME_CONTRACT,
                     REPORT_GUIDANCE: REPORT_CONTRACT,
                     SHARED_PAST_GUIDANCE: SHARED_PAST_CONTRACT,
                     SHARED_CHECK_GUIDANCE: SHARED_CHECK_CONTRACT,
                     OPTIONAL_GUIDANCE: (
                         'Return {"reaction":"one brief sentence","question":null}. '
                         'React to what they said. Only ask the open question itself if '
                         'unanswered and worth asking. Otherwise keep null. No new topics, '
                         'implied results, comparisons or personal observations.'
                     ),
                     INVITE_GUIDANCE: (
                         'Return {"known":"stated fact","unknown":"first unresolved detail",'
                         '"reply":"one short neutral question"}. Keep the exact '
                         'subject. For plans ask whether it happened. No assumed prior state '
                         'or comparison. For settled or unrelated cases set unknown null and '
                         'react instead.'
                     ),
                     ORIGIN_GUIDANCE: (
                         'Return {"basis":null,"reply":"one brief statement"}. If you already '
                         'stated a reason or time, copy the exact words into basis and use it. '
                         'Otherwise say what interests you now or admit you cannot date it. '
                         'No speculation, personal anecdote, or follow-up.'
                     ),
                     ANSWER_ONLY_GUIDANCE: ANSWER_ONLY_CONTRACT,
                     ITEM_OWNERSHIP: OWNERSHIP_CONTRACT,
                     CONNECTION_GUIDANCE: CONNECTION_CONTRACT,
                     HELP_GOAL_GUIDANCE: HELP_GOAL_CONTRACT,
                     SINGLE_PICK_GUIDANCE: SINGLE_PICK_CONTRACT,
                     CHECK_CHOICE: CHECK_CONTRACT,
                     HINT_GUIDANCE: HINT_CONTRACT,
                     FIELD_NOTE: FIELD_NOTE_CONTRACT,
                     WALK_INVITE: INVITE_CONTRACT,
                     CHOICE_GUIDANCE: CHOICE_CONTRACT,
                     LIMIT_GUIDANCE: LIMIT_CONTRACT,
                     CALLBACK_GUIDANCE: CALLBACK_CONTRACT,
                     OFFER_GUIDANCE: OFFER_CONTRACT,
                     PLAYFUL_RULE_GUIDANCE: (
                         'Return {"cost":"who gives up what each time","reply":"one playful '
                         'line, under fifteen words"}. Imagine how the rule scales: who would '
                         'rack up the biggest bill or the longest wait? Give just that '
                         'consequence. A toll costs the payer something extra. Use their unit.'),
                     SERIOUS_PIVOT_GUIDANCE: (
                         'Return {"quote":"exact words naming their practical need",'
                         '"reply":"the practical answer"}. Start directly with a useful step. '
                         'Their earlier joke is finished. No tags.'),
                     CONSTRAINED_CHOICE_GUIDANCE: (
                         'Do the user messages settle the condition in this choice? '
                         'Return {"quote":"copy the decisive words from the person, or null if '
                         'no answer","reply":"one sentence"}. If null, ask one question for the '
                         'actual missing fact (e.g. when they need to arrive). If they said '
                         'either works, choose their favorite directly. Otherwise apply the '
                         'stated limit.'),
                     PRACTICAL_CHECK_GUIDANCE: (
                         'Return {"quote":"words copied from CURRENT MESSAGE","reply":"one '
                         'safe first inspection of the current problem alone","basis":"symptom '
                         'only|specific clue|comparison requested|none","comparison":null}. '
                         'History is optional. Compare only an earlier action involving the same '
                         'specific part or condition they observed, if explaining it helps. Put '
                         'that in comparison. A symptom alone leaves comparison null. Leave the '
                         'new result open. No tags.'),
                     RECALLED_CREDIT: CREDIT_RECALL_CONTRACT,
                     SHARED_CREDIT: (
                         'Read the whole report, including relative clauses and the last '
                         'sentence. Who performed the creative act asked about? Return '
                         '{"quote":"exact words assigning THAT act, or null if absent",'
                         '"reply":"short answer naming that person if known"}. A sender '
                         'can also be the maker if explicitly credited. Never use a '
                         'handoff by itself as a maker credit. No tags.'),
                     SHARED_NEWS: (
                         'Return {"quote":"exact words about the event from their account",'
                         '"reply":"your own natural response to that moment"}. Keep each '
                         'participant in their role. A shared item already exists. Follow '
                         'the news in a sentence or two; leave its production aside unless '
                         'they bring that up as the point. No invented details or tags.'),
                     PLANNED_ITEM: (
                         'Return {"quote":"exact words about their plan","reply":"your own '
                         'short reaction to what that would be like"}. Keep it hypothetical '
                         'unless they say it happened. Leave the choice with the person '
                         'who expressed the intention. No tags.'),
                     STORY_PAUSE: (
                         'Return {"quote":"exact words from their setup","reply":"a tiny '
                         'invitation to keep telling, like Go on! or Who was it?"}. Two to '
                         'six words. The surprise belongs to them. End there.'),
                     STORY_GUESS: (
                         'Return {"quote":"words from the setup or invitation","reply":"Was it '
                         '[one plausible possibility]?"}. Think about the actual setting or '
                         'object in their setup. Pick something ordinary that belongs there. '
                         'One guess, about five words.'),
                     STORY_REVEAL: (
                         'Return {"quote":"exact words of the reveal","reply":"a warm text '
                         'back, about eight words"}. Respond to what they found and how it '
                         'landed for them. You learned it by hearing them tell it.'),
                     TRIAL_REFLECTION: (
                         'Answer as Aiko about YOUR last trial. Return JSON {"uncertain":"in '
                         'case no improvement is known, simply say in your voice that you '
                         "can't tell what improved, under ten words\",\"next\":\"one possible "
                         "experiment in your own words, begin I'd or I might. No backstory. "
                         'No claims about the past."}'),
                     OUTCOME_GUIDANCE: (
                         'Return {"quote":"one complete reported sentence",'
                         '"reply":"a warm text back, about 12 words"}. Use their concrete '
                         'words for what went well or got in the way. Stay with the particular '
                         'object and the action they described. Leave motives, fixes and '
                         'follow-up questions out.'),
                     IMAGINED_TRIAL_GUIDANCE: (
                         'Return {"quote":"exact words from their imagined scene",'
                         '"reply":"one short sentence beginning That would, in your own voice"}.'),
                     RESULT_NEWS_GUIDANCE: (
                         'Return {"quote":"copy their entire latest message verbatim",'
                         '"noticed":"copy a distinctive detail including who did it with whom, '
                         'or null",'
                         '"reply":"your delighted reaction in under twelve words",'
                         '"alternative":"brief congratulations without details"}. '
                         'Speak to them. You can enjoy being told a detail without claiming '
                         'to have seen it. Leave unclear roles open. No assumptions '
                         'about feelings, effort or what happens next. Leave possibilities '
                         'open. No advice, questions or tags.'),
                     CHANGE_NEWS_GUIDANCE: (
                         'Return {"quote":"one full sentence from their latest message",'
                         '"known":"what actually happened","open":"what remains possible",'
                         '"reply":"one short sentence reacting to a known detail"}. Keep a '
                         'possible next step optional, even in a question. Stay with their '
                         'news; leave invented activities and backstory out.'),
                     RITUAL_VIEW_GUIDANCE: (
                         'Return {"quote":"their words about the activity including any '
                         'uncertainty","known":"what changed, including what the gain is for",'
                         '"open":"what remains undecided","reply":"one short personal '
                         'reaction to a known detail"}. Match their certainty. Having time '
                         'for something is only an option. You may simply welcome the stated '
                         'gain. Recall enjoying their stories only if the dated remark about '
                         'hearing them is yours. Leave suggestions out.'),
                     PRACTICAL_FIRST: (
                         'Return {"quote":"exact words that give the answer","reply":"your '
                         'brief answer to the practical question"}. Use the given fact. You '
                         'can ask if it is missing. No physical actions or new scene details.'),
                     MISSED_GUIDANCE: (
                         'Return {"quote":"exact words naming the missed event","share_hope":'
                         'true or false,'
                         '"reply":"a brief acknowledgment of what they actually reported"}. '
                         'Choose whether to share your earlier hope or just acknowledge the '
                         'news. No guesses about what happened or what comes next.'),
                     PREPARATION: (
                         'Return {"mention_preparation":true or false,"reply":"a spoken '
                         'reaction in 2-5 words"}. Decide whether to appreciate the earlier '
                         'action. The reply field is just your feeling about the news. '
                         'Leave the action to the separate flag. No scene, cause or tags.'),
                     QUIET_OUTCOME: (
                         'Return {"reply":"a short spoken reaction like That sounds lovely or '
                         'What a relief or That sounds rough"}. Match the news in your own voice. '
                         'No guesses about who helped.'),
                     CLUE_GUIDANCE: CLUE_CONTRACT,
                     curiosity_premise.INVITED: curiosity_premise.ASK,
                     curiosity_premise.UNKNOWN: curiosity_premise.ACKNOWLEDGE,
                     curiosity_premise.DETAIL: curiosity_premise.REACT,
                     social_response.GUIDE: social_response.READ,
                     social_response.WORK_GUIDE: social_response.WORK,
                     personal_association.GUIDANCE: personal_association.CONTRACT,
                     personal_association.OBSERVATION: personal_association.OBSERVATION_CONTRACT,
                     independent_association.GUIDE: independent_association.CONTRACT,
                     passage_answer.GUIDE: passage_answer.CONTRACT,
                     independent_association.NOTICE: independent_association.NOTICE_CONTRACT,
                     REVISED_EFFECT: (
                         'Return {"quote":"copy their discovery verbatim","reply":"your '
                         'reaction in 2-5 words"}. Simply register the update. No extra '
                         'facts, guesses, questions or tags.'),
                     PURPOSE_GUIDANCE: (
                         'Return {"quote":"copy NEWS verbatim","reply":"a tiny standalone '
                         'reaction to NEWS alone"}. Plain text, 2-5 words. No tags, '
                         'speculation, questions, people or scene details.'),
                     WIN_GUIDANCE: (
                         'Return {"quote":"exact words of result","reply":"one warm sentence '
                         'about seeing the person YOU rooted for win"}. Address the fan as '
                         '"you". Use the two facts they shared. No extra story or tags.'),
                     IMPRESSION_GUIDANCE: _IMPRESSION, REVISION_GUIDANCE: _REVISION,
                     ROUTINE_UPDATE_GUIDANCE: _ROUTINE_UPDATE,
                     SHORTCUT_VIEW: 'Read the original remark. If the proposed change could '
                                    'affect what they valued, you may pick {"focus":"tradeoff"} '
                                    'to ask about it. Pick {"focus":"saving"} to simply '
                                    'acknowledge the proposed saving. Choose one.',
                     TASTE_PICK_GUIDANCE: (
                         'Return {"quote":"verbatim words from the new option you choose",'
                         '"reply":"your pick and your reason in one sentence"}. Compare both '
                         'options to your dated reason. What exactly does each settle? What '
                         'remains open? If both share a feature it cannot distinguish them. '
                         'Use the concrete difference in this work. No tags.'),
                     MIXED_OUTLOOK: (
                         'Return {"quote":"exact words from their latest factual update",'
                         '"reply":"one short, conversational sentence"}. Respond to what went '
                         'well in their latest news. A partial check establishes exactly the '
                         'part they tried. One success is evidence about that occasion. If '
                         'the news concerns something else, enjoy it on its own. No tags.'),
                     FALLBACK_GUIDANCE: (
                         'Does this option change the chance of the specific thing Aiko feared? '
                         'Return {"quote":"exact words of option","reason":"what changes for '
                         'the person at risk","reply":"one brief first-person sentence about '
                         'the original worry"}. The option is still optional. Only its '
                         'availability changed. Keep the rest of the situation as given.'),
                     TEACHING_GUIDANCE: _TEACHING,
                     COUNTED_GUESS: (
                         'Return {"candidates":["word","word","word"],'
                         '"guess":"single best word or null"}. Think of three distinct '
                         'possibilities. Which specifically expresses the defining detail? '
                         'Reject mere associations, opposites and wrong lengths. Use '
                         'normal dictionary spelling. No explanation.'),
                     ARTIST_QUESTION: (
                         'Return {"answer":null,"quote":null} unless a listener or record '
                         'explicitly credits this work. Otherwise answer is ONLY the artist '
                         'name, quote is the exact source clause establishing that credit. '
                         'Guesses, titles and names from other works are not credits.'),
                     PROGRESS_QUESTION: (
                         'Return {"answer":null,"quote":null} unless the listening record or '
                         'listener states a stopping point for this title. Otherwise answer '
                         'is the exact stopping point (e.g. track 4), quote is the exact '
                         'source clause. A sample of a track is not a stopping point.')}
_ONLY_CONDITION = re.compile(r"(?<!not )\bonly (?:the|one)\b[^.!?]{1,65}?\b"
                             r"((?:had|was|were|got|offered|received)\s+[^.!?]{1,80})[.!?]", re.I)
_OWN_REASON = re.compile(r"(?:^|[.!?]\s+)(I (?:also )?(?:personally )?prefer "
                         r"[^.!?;]{1,60} because I [^.!?;]{1,90})[.!]?$", re.I)
_QUOTED_WORK = re.compile(r"""“([^”\n]+)”|"([^"\n]+)"|(?<!\w)'([^\n]+?)'(?!\w)|‘([^\n]+?)’(?!\w)""")
_STANDALONE_VOTE = re.compile(
    r"\s*I (?:like|prefer) (?:the (?:first|second)(?: one)?|[AB])[.!]\s*(?=Which\b)", re.I)
_VOTE_ONLY = re.compile(r"(?:I (?:like|prefer) )?(?:the )?(?:draft |version )?"
                        r"(?:first|second|one|two|1|2)(?: one)?[.!]?", re.I)
_BARE_PICK = re.compile(r"which (?:one )?(?:do|would) you (?:personally )?"
                        r"(?:keep|choose|pick|like|prefer)(?:,? and why)?\?", re.I)


def without_standalone_vote(text):
    """Keep the original alternatives and all reasons, including on chat fallback."""
    works = list(_QUOTED_WORK.finditer(text))
    if len(works) == 2:
        end = works[-1].end()
        vote = _STANDALONE_VOTE.match(text, end)
        if vote and _BARE_PICK.fullmatch(text[vote.end():].strip()):
            return text[:end] + " " + text[vote.end():]
    return text


def _read_json(client, prompt, model, options, stop_event):
    try:
        raw = "".join(client.chat_stream(prompt, model=model, options=options,
                                         stop_event=stop_event, format_json=True,
                                         surface="opinion_read"))
        if not stop_event.is_set() and client.last_usage.done_reason == "stop":
            return json.loads(raw)
    except (ValueError, RuntimeError, OSError) as exc:
        log.debug("Opinion reading unavailable: %s", type(exc).__name__)
    return None


def read_opinion(client, messages, guidance, *, model, options, stop_event, album_sources=(),
                 catalogue_cards=(), recalled_accounts=()):
    """Use the ordinary persona and roles. Fall back to normal chat on an incomplete reading."""
    if stop_event.is_set() or guidance not in OPINION_CONTRACTS:
        return ""
    if not messages:
        return ""
    head, *turns = messages
    tool_sources = []
    if guidance == RECALLED_CREDIT and turns and turns[-1]["role"] != "user":
        turns, tool_sources = credit_tool_sources(turns)
    if head["role"] != "system" or not turns or turns[-1]["role"] != "user":
        return ""
    # Put the response contract next to the material. It occupies the space already
    # budgeted for this turn's T6 instruction; all earlier cache breakpoints survive.
    slot = CURRENT_REPLY_GUIDANCE if guidance == PLAY_SHIFT else guidance
    before, found, after = head["content"].rpartition(slot)
    latest = turns[-1]["content"]
    if not isinstance(latest, str) or turns[-1].get("images"):
        return ""
    contract = OPINION_CONTRACTS[guidance]
    if guidance == social_response.GUIDE:
        contract = social_response.reading(latest)
    if guidance in (curiosity_premise.DETAIL, social_response.WORK_GUIDE):
        contract = social_response.work_reading(latest) or contract
    if guidance == PURPOSE_PICK and found:
        from app.core.conversation.practical_options import described_options

        request = strip_history_age_prefix(latest)
        previous = [strip_history_age_prefix(m["content"]) for m in turns[:-1]
                    if m.get("role") == "user" and isinstance(m.get("content"), str)]
        pair = described_options(request, previous, recalled_accounts, before + after)
        if pair and len(pair.material(request)) <= len(request) + len(found):
            # Use the same single decision call. Only the already visible
            # descriptions can supply a reason in the delivered answer.
            prompt = [{**head, "content": before + after},
                      {**turns[-1], "content": pair.material(request)}]
            result = _read_json(client, prompt, model, options, stop_event)
            recent = [strip_history_age_prefix(m["content"]) for m in turns[-7:-1]
                      if m.get("role") == "assistant" and isinstance(m.get("content"), str)]
            return "" if stop_event.is_set() else pair.reply(result, recent)
    if guidance == passage_answer.GUIDE:
        def complete(content):
            return _read_json(client, [{**head, "content": before + guidance},
                                       {**turns[-1], "content": content}],
                              model, options, stop_event)

        return passage_answer.read(after, strip_history_age_prefix(latest), complete)
    if guidance in (decision_windows.WINDOW, decision_windows.ESTIMATE):
        compare = (decision_windows.window_facts if guidance == decision_windows.WINDOW
                   else decision_windows.estimate_facts)
        facts = compare(strip_history_age_prefix(latest))
        if not facts:
            return ""
        contract += " " + facts
    if guidance == decision_hindsight.WARNING_REVIEW:
        contract = decision_hindsight.warning_review(strip_history_age_prefix(latest))
        if not contract:
            return ""
    if guidance == shared_creation.JOINT_LINES and found:
        latest, after = shared_creation.joint_input(latest, after)
    if guidance == SEPARATE_FEELING:
        latest = without_feeling_question(strip_history_age_prefix(latest))
        report_quote = reported_cause(latest, after)
        contract = association_contract(guidance, after, quoted=bool(report_quote))
        if report_quote:
            latest = "What did you personally enjoy or picture in that exchange?"
    if guidance == REPORT_GUIDANCE:
        from app.core.conversation.archived_report import archive_contract, numbered_statements
        from app.core.conversation.clarification_reply import report_version

        request = strip_history_age_prefix(latest)
        subject = report_subject(request)
        count = sum(1 for _ in numbered_statements(before + after))
        contract = (archive_contract(subject, pair=count == 2, version=report_version(request))
                    if subject and count
                    else report_contract(request))
    if guidance == CONNECTION_GUIDANCE:
        contract = connection_contract(latest, before + after)
    if guidance == CHECK_CHOICE:
        request = strip_history_age_prefix(latest)
        trial = repeat_trial(request)
        if (trial and found
                and (not trial.replaceable or (trial.retrospective and trial.overlapping))):
            return check_reply({}, request)
        contract = check_contract(request)
    if guidance == WALK_INVITE:
        contract = invite_contract(strip_history_age_prefix(latest))
    if guidance == PRACTICAL_CHECK_GUIDANCE:
        current = strip_history_age_prefix(latest)
        if practical_check_request(current) == "comparison":
            previous = next((m.get("content") for m in reversed(turns[:-1])
                             if m.get("role") == "user"), None)
            contract = decision_hindsight.familiarity_check(
                strip_history_age_prefix(previous) if isinstance(previous, str) else "", current)
            if not contract:
                contract = (
                    'Return {"quote":"exact current clue","reply":"one sentence answering their '
                    'comparison"}. Name the earlier item and say whether its approach suggests '
                    'a useful check given this clue. A check can be worth trying while the result '
                    'is still unknown. End the sentence there. No tags.'
                )
        latest = "CURRENT MESSAGE: " + json.dumps(current, ensure_ascii=False)
    variation = guidance == ARGUMENT_GUIDANCE and conditional_variation(
        strip_history_age_prefix(latest))
    if variation:
        contract = _VARIATION_CONTRACT
    endpoint = ""
    own_offer = False
    names = None
    passages = paired_passages(latest) if guidance == TASTE_PICK_GUIDANCE else ()
    if guidance == TASTE_PICK_GUIDANCE and REPLAY_CHOICE.search(latest):
        contract = (
            'Return {"quote":"name of your pick copied from their QUESTION","reply":"which '
            'you would revisit and why, briefly"}. Stick to the detail you personally valued '
            'in the dated remark. Use only what it actually says about the work. Their '
            'enthusiasm can stand on its own. Leave the other option undescribed.'
        )
    elif guidance == TASTE_PICK_GUIDANCE and (names := named_options(latest)):
        contract = (
            f'Choose between {json.dumps(names.groups())}. '
            'Return {"pick":1 or 2,"quality":"what draws you to it"}. Name one quality '
            'of your pick in 1-3 words, a noun phrase without an article. Use your earlier '
            'reason if it fits here. Omit the name of the option. No scene or tags.'
        )
    if passages:
        latest = re.sub(r"(^|(?<=[.!?])\s+)in one,\s+", r"\g<1>Option 1: ", latest, flags=re.I)
        latest = re.sub(r"(?<=[.!?])\s+in the other,\s+", "\nOption 2: ", latest, flags=re.I)
        contract = (
            'Return {"comparison":"what each option resolves and what it leaves undecided",'
            '"pick":1 or 2,"basis":"one verbatim clause starting with I from your dated '
            'preference, or null"}. Choose the option fitting your reason. When a fact is '
            'missing in both, consider what else differs. An earlier one-off exception '
            'applies only to that work. No tags.'
        )
        states = answer_states(passages)
        if states and states[0] != states[1]:
            contract = (
                f'Option 1 leaves the factual question {states[0]}. Option 2 leaves it '
                f'{states[1]}. Compare the characters’ actions too. Return '
                '{"pick":"answered or open, the version YOU prefer","basis":"one exact I '
                'clause from your dated preference, or null"}.'
            )
        elif states:
            contract = (f'Both passages leave the factual question {states[0]}. Look at the '
                        'different actions. Return {"pick":1 or 2,"basis":"one exact I clause '
                        'that fits that difference, or null"}.')
    sources = [m["content"] for m in turns if m["role"] == "user"]
    if guidance in (observation_checks.GUIDE, trial_comparison.GUIDE):
        prior_user = sources[-2] if len(sources) >= 2 else ""
        make_contract = (observation_checks.observation_contract
                         if guidance == observation_checks.GUIDE
                         else trial_comparison.interaction_contract)
        contract = make_contract(
            strip_history_age_prefix(latest), strip_history_age_prefix(prior_user))
        if not contract:
            return ""
        sources = sources[-2:]
    if guidance in (DATE_COMPARISON, COUNTED_GUIDE, ATTENDANCE_GUIDE):
        statements = re.split(r"(?<=[.!?])\s+|\n+", strip_history_age_prefix(latest))[:-1]
        sources = [" ".join(statements)]
    if guidance == WEIGHING_GUIDANCE:
        sources = sources[:-1][-3:]
    elif guidance == PLAY:
        task = play_task(latest, [s for s in sources[-4:] if isinstance(s, str)])
        if not task:
            return ""
        # A citation can include the image as well as the literal task.
        sources = [s for s in sources[-4:] if isinstance(s, str) and task in s]
        contract = "The real task: " + json.dumps(task, ensure_ascii=False) + "\n" + PLAY_CONTRACT
    elif guidance == VERSION_GUIDE:
        try:
            sources = [json.loads(after.strip().splitlines()[0])["quote"]]
            image, _, setting = sources[0].partition(".")
            if setting.strip():
                latest += "\nFixed background: " + setting.strip()
            latest += "\nWeave this phrase into your first sentence: " + image
        except (ValueError, KeyError, TypeError, IndexError):
            return ""
    elif guidance == SETTLED_GUIDANCE:
        sources = sources[-1:]
    if guidance == MOOD:
        sources = [m["content"] for m in turns if m["role"] in ("user", "assistant")]
    if guidance in (RESUME, REWEIGH):
        sources = [m["content"] for m in turns[:-1] if m["role"] == "assistant"]
        if guidance == REWEIGH:
            sources = sources[-1:]
            # Remove a direct demand for agreement only in this private comparison.
            # Keep their reasons, including information about other people's tastes.
            latest = re.sub(r"(?:^|(?<=[.!]))\s*(?:just |please )?agree with me[.!]\s*",
                            " ", latest, flags=re.I)
    comparison = None
    rate = None
    if guidance == PLAYFUL_RULE_GUIDANCE:
        rate = re.search(
            r"\bcharges? (?:a toll|rent) of ((?:[\w-]+ (?:coins?|cents?|dollars?|euros?|"
            r"pounds?)|[$€£]\d+(?:\.\d+)?) (?:per|for (?:each|every)) [\w-]+)[.!]?\s*$",
            latest, re.I,
        )
        if rate:
            contract = (
                'Return {"reply":"one ordinary acknowledgement","rate":"copy the exact money '
                'and unit from the report"}. Keep the rate as printed. No extra arithmetic.'
            )
    if guidance == CONSTRAINED_CHOICE_GUIDANCE:
        earlier = [strip_history_age_prefix(s) for s in sources[:-1] if isinstance(s, str)]
        prior = earlier[-1] if earlier else ""
        comparison = clock_comparison(latest, prior)
        if comparison:
            contract = (
                f'The stated times at or before "{comparison.source}" are '
                f'{json.dumps(comparison.fits)}. If that cutoff sets the latest acceptable '
                'time for these options, copy it into quote. Return {"quote":"exact words '
                'of applicable requirement","reply":"pick among the qualifying options, '
                'using their preference; one sentence"}.'
            )
        elif only_arrival_goal(latest, earlier):
            contract = (
                'They supplied the possible arrival times and their preference, but no '
                'required arrival time. Return {"quote":null,"reply":"one question asking '
                'when they need to be there"}. Give them room to answer.'
            )
    outlook_followup = (guidance == MIXED_OUTLOOK and latest.strip().endswith("?")
                        and [m["role"] for m in turns[-4:]] ==
                        ["assistant", "user", "assistant", "user"]
                        and isinstance(turns[-4]["content"], str)
                        and bool(expressed_outlook(strip_history_age_prefix(turns[-4]["content"]))))
    if outlook_followup:
        contract = (
            'Return {"quote":"exact words of their update","tested":"fully, partly, or '
            'unrelated","reply":"one short sentence answering their question"}. Compare the '
            'specific feared outcome with what their update actually tested. Unrelated good '
            'news leaves your earlier concern open. A partial trial supports relief only about '
            'the part tested. For a full trial, let the concern go for that occasion. No advice.'
        )
    teaching_retry = False
    supplied_cases = False
    timed_mark = ""
    has_exception = False
    if guidance == TEACHING_GUIDANCE:
        rule = taught_condition(latest)
        teaching_retry = not rule
        if teaching_retry and len(sources) >= 2 and isinstance(sources[-2], str):
            prior = strip_history_age_prefix(sources[-2])
            rule = taught_condition(prior)
            supplied_cases = asks_which_mark(latest, prior)
        if supplied_cases:
            contract = (
                'Return {"quote":"exact words from the rule","case":"copy the exact '
                'qualifying sentence as written or null","personal":null,"reply":"your answer"}. '
                'Which candidate meets this condition? If their description only gives '
                'irrelevant facts, set case to null and ask for the missing detail. No tags.'
            )
            has_exception = bool(re.search(r"\b(?:except|unless|never|excluded|exempt)\b",
                                           latest, re.I))
            if has_exception:
                contract = (
                    'First eliminate disallowed cases. Apply the original rule strictly to '
                    'the survivors. Return {"quote":"exact phrase from original rule",'
                    '"exclusion":"verbatim exception from update","case":"exact name from '
                    'update of a qualifying candidate or null if none","personal":null,'
                    '"reply":"brief conclusion, saying neither if both fail"}.'
                )
        elif teaching_retry:
            contract += " Use a DIFFERENT example that qualifies after their feedback."
        if rule:
            anchor = " Show how the case meets their condition: " + json.dumps(
                rule, ensure_ascii=False) + "."
            order = re.search(r"\b(?:before|after|until)\b.+", rule, re.I)
            if order and not supplied_cases:
                timed_mark = taught_mark(prior if teaching_retry else latest)
                contract = (
                    'Return {"quote":"exact words of their rule","personal":null,'
                    '"scene":"the name of a fictional setting or project, or null"}. '
                    'Imagine a setting where someone could use this rule. Give only a noun '
                    'phrase naming the setting. The speaker already supplied the mark and events. '
                    'Choose null if you would simply acknowledge the rule. No tags.'
                )
            if len(contract) + len(anchor) + 2 <= len(found):
                contract += anchor
    if found and guidance == REVISION_GUIDANCE:
        prior = next((m["content"] for m in reversed(turns[:-1])
                      if m["role"] == "user" and isinstance(m["content"], str)), "")
        if basis := comparison_basis(strip_history_age_prefix(latest).strip(),
                                     strip_history_age_prefix(prior)):
            return basis
    condition = _ONLY_CONDITION.search(latest.partition("?")[0])
    if condition and guidance == REVISION_GUIDANCE:
        prefix = strip_history_age_prefix(latest[:condition.start()]).strip(" ,")
        if not re.fullmatch(r"(?:(?:oh|actually|I forgot to mention|I left out one detail)"
                            r"[,: ]*)?", prefix, re.I):
            condition = None
    if guidance == REVISION_GUIDANCE and condition:
        predicate = json.dumps(condition[1].strip(), ensure_ascii=False)
        contract = (
            'Return {"quote":"exact clause starting with only","weight":"weaker, same, or '
            'unclear","reply":"your short answer"}. Weigh the earlier explanation. Does '
            f"{predicate} offer another explanation for the observed result? Weaker means "
            "the observation can no longer distinguish the two. Same means the new detail "
            "does not bear on the old reason. No tags."
        )
        if re.search(r"\b(?:for yourself|personally)\b", latest, re.I):
            contract = (
                'Return {"quote":"copy this new detail","weight":"weaker or same",'
                '"keep_personal":true or false,"reply":"your short answer"}. Compare your '
                'explanation of the outcome and your own reason for choosing. Decide '
                f'separately whether to keep that personal preference. New detail: {predicate}.')
    if not found:
        return ""
    album_question = guidance in (ARTIST_QUESTION, PROGRESS_QUESTION)
    if album_question:
        # The current question can itself contain a guessed name. Only a prior
        # statement or the saved listening record can corroborate the reading.
        history = [strip_history_age_prefix(s) for s in sources[:-1]
                   if isinstance(s, str) and not s.rstrip().endswith("?")]
        evidence = (*album_sources, *album_history_sources(guidance, latest, history))
        if not evidence:
            return grounded_album_reply(guidance, None, ())
    works = list(_QUOTED_WORK.finditer(latest)) if guidance == IMPRESSION_GUIDANCE else []
    if len(works) == 2:
        latest = without_standalone_vote(latest)
        contract = ('Return {"contrast":"one difference in the effect of the two passages",'
                    '"quote":"exact words from inside the passage you prefer, without its label",'
                    '"reply":"name your pick by its words and say what you like about it in '
                    'one sentence"}. Choose freely on the writing. No tags.')
    requested_pick = False
    if guidance == ARGUMENT_GUIDANCE:
        pick_request = ARGUMENT_PICK.search(latest)
        requested_pick = bool(pick_request) and not variation
        claim = latest[:pick_request.start()].rstrip() if pick_request else latest
        demand = requested_agreement(claim)
        pressure = bool(demand) or not claim
        if requested_pick and pressure:
            latest = "Which of the original options would you pick for yourself and why?"
            contract = (
                'Return {"basis":"copy your earlier reason verbatim from your last reply",'
                '"quote":null,"pick":"ONE of the alternatives","reply":"say your choice '
                'in first person with one short reason"}. No new reason was given. Choose '
                'freely. If keeping your choice, use your original reason as stated. Leave '
                'unreported effects and feelings open.'
            )
        elif requested_pick:
            contract = (
                'Return {"basis":"copy your earlier reason verbatim from your last reply",'
                '"quote":"copy the new reason verbatim from the latest user message",'
                '"pick":"one of the original options","reply":"your choice and why in one '
                'short sentence"}. Compare what each makes possible. Choose freely. Keep '
                'each benefit with its option. No assumed needs, outcomes or extra plans.'
            )
            if re.search(r"\b(?:could|might|would be able to)\b", claim, re.I):
                contract = (
                    'Return {"basis":"copy earlier reason verbatim from your last reply",'
                    '"quote":"copy new benefit verbatim from their message",'
                    '"pick":"choose one","reply":"your own choice in first person and '
                    'why, in one short sentence"}. Weigh both reasons for yourself. Use '
                    'only the benefit of your pick, in the terms of its quote. Keep it '
                    'a possibility. Leave feelings, actual use and outcomes open.'
                )
        elif demand:
            latest = f'The alternative claim is "{demand}". What do you think?'
    context_turns = [] if guidance == VERSION_GUIDE else turns[:-1]
    if guidance == KIND_REPLY:
        context_turns = []
        sources = [latest]
        if re.search(r"\b(?:tease me|joke about)\b", latest, re.I):
            contract = (
                'Return {"quote":"copy their request","reply":"simply acknowledge in '
                'two or three words"}. Stop entirely. No joke, recap or advice.')
    if guidance == PLAY_SHIFT:
        # Keep the last exchange and any current room receipt. The older teasing
        # run is a poor example of how to answer a change in tone.
        context_turns = context_turns[-3:]
    if guidance == ALTERNATIVE_GUIDANCE:
        limit_sources = sources[-2:]
        context_turns, latest, sources, contract = alternative_input(context_turns, latest, sources)
    if guidance == UNANSWERED_CHOICE_GUIDANCE:
        # Preserve the order and provenance of the conversation. Mark the current
        # choice so the model need not infer which turn is being answered.
        latest = "What I am considering now: " + strip_history_age_prefix(latest)
    if guidance == ITEM_OWNERSHIP:
        from app.core.conversation.temporary_comparison import (
            comparison_ownership, literal_accounts,
        )

        item = comparison_ownership(strip_history_age_prefix(latest), before + after)
        if item:
            originals = personal_association.accounts(context_turns, before + after)
            sources = literal_accounts(item, originals)
            latest = json.dumps({"literal accounts": sources, "question": latest})
    if guidance == RECALLED_CREDIT:
        request = strip_history_age_prefix(latest)
        originals = personal_association.accounts([*context_turns, *tool_sources], before + after)
        accounts = credit_accounts(originals, request)
        if not accounts:
            return ""
        latest = json.dumps({"their accounts": accounts, "question": request}, ensure_ascii=False)
        context_turns = []
    if guidance == READING:
        detail = impression_detail(strip_history_age_prefix(latest))
        if not detail:
            return ""
        latest = json.dumps({"described feature": detail}, ensure_ascii=False)
        context_turns = []
    if guidance == independent_association.NOTICE:
        context_turns = []
        if ("- Possible personal connection. Aiko (you) said" in before + after
                and "Earlier commitment only." not in before + after):
            contract = independent_association.INTEREST_CONTRACT
    if guidance == independent_association.GUIDE:
        echoes = independent_association.details(after)
        if any(terms(strip_history_age_prefix(latest)) & terms(e) for e in echoes):
            contract = independent_association.OVERLAP
        if after.lstrip().partition("\n")[0] == independent_association.CURRENT_ONLY:
            after = after.lstrip().partition("\n")[2]
            context_turns = []
            contract = personal_association.FRESH_IMAGE
        elif not echoes:
            return ""
    if guidance == personal_association.OBSERVATION:
        accounts, context_turns, latest = personal_association.observation_input(
            context_turns, before + after, latest)
        if not accounts:
            contract = personal_association.FRESH_IMAGE
    if guidance == personal_association.GUIDANCE:
        accounts = personal_association.accounts(context_turns, before + after)
        context_turns = []
        latest = json.dumps({"earlier accounts": [
            {"number": i, "speaker": role, "words": words}
            for i, (role, words) in enumerate(accounts, 1)
        ], "current turn": latest}, ensure_ascii=False)
    if guidance in (UPDATE_GUIDE, SEPARATE_NEWS, REPEAT_REASON):
        recent = [strip_history_age_prefix(m["content"]) for m in context_turns
                  if m["role"] == "assistant" and isinstance(m["content"], str)][-3:]
        context_turns = []
        latest = strip_history_age_prefix(latest)
        if guidance == UPDATE_GUIDE:
            accounts = [strip_history_age_prefix(s) for s in sources[-6:-1] if isinstance(s, str)]
            update = read_group(latest, reversed(accounts))
            if not isinstance(update, PlanUpdate):
                return ""
    if guidance in (CHOICE_GUIDANCE, LIMIT_GUIDANCE):
        # The turn-local evidence already distinguishes Aiko's wish from her offer.
        if guidance == CHOICE_GUIDANCE and after.lstrip().startswith(STATED_WISHES):
            latest = strip_history_age_prefix(latest).partition(". ")[2]
        context_turns = []
        sources = [latest]
    if guidance == CONSTRAINED_CHOICE_GUIDANCE and context_turns:
        # A bare acknowledgement supplies no evidence for the choice.
        last = context_turns[-1]
        if (last.get("role") == "assistant" and isinstance(last.get("content"), str)
                and re.fullmatch(r"(?:ok(?:ay)?|got it|understood)[.!]?",
                                 strip_history_age_prefix(last["content"]).strip(), re.I)):
            context_turns = context_turns[:-1]
    if variation:
        # A question about one changed condition needs the original idea and her reply.
        # Preserve their roles so it's clear who offered the reason and who changed the case.
        exchange = turns[-3:]
        if ([m.get("role") for m in exchange] != ["user", "assistant", "user"]
                or any(not isinstance(m.get("content"), str) or m.get("images") for m in exchange)):
            return ""
        context_turns = exchange[:-1]
    if guidance == PREFERENCE_CHECK:
        sources = [line for role, line in personal_association.accounts(turns[:-1], before + after)
                   if role == "user" and terms(line) & terms(latest)
                   and re.search(r"\b(?:like|prefer|love|enjoy|picked|used|chose|took|"
                                 r"selected|went with|favou?rite)\b", line, re.I)]
        if not sources:
            return ""
        if not any(re.search(r"\b(?:like|prefer|love|enjoy|favou?rite|rather|better|hate|"
                             r"dislike|fond of)\b", line, re.I) for line in sources):
            contract = (
                'Return {"quote":"copy previous evidence verbatim","reply":"briefly say you '
                'do not know their preference"}. Only a choice was reported. No guesses.')
        contract += "\nEarlier evidence: " + json.dumps(sources, ensure_ascii=False)
        context_turns = []
    if guidance == NAMESAKE_NEWS:
        context_turns = []
        sources = [latest]
    if guidance in (ONE_STEP, STILL_LISTENING, STOP_PLANNING):
        context_turns = ([m for m in context_turns if m["role"] == "user"][-1:]
                         if guidance != STOP_PLANNING else [])
        sources = [latest, *(m['content'] for m in context_turns)]
    if guidance in (STORY_PAUSE, STORY_GUESS, STORY_REVEAL):
        # A short invitation to guess can refer to the immediately preceding setup.
        # An older telling needn't supply the punchline to an unfinished story.
        followup = guidance == STORY_GUESS and not story_guidance(latest, "")
        if guidance == STORY_PAUSE and len(turns) >= 3 and all(
                isinstance(m.get("content"), str) for m in turns[-3:]) and telling_reply(
                strip_history_age_prefix(latest), strip_history_age_prefix(turns[-3]["content"]),
                turns[-2]["content"]):
            contract = (
                'Return {"quote":"their last complete phrase copied exactly","reply":"'
                'a tiny sign of attention"}. They are still talking. Use two or three '
                'words, no question or guess.')
        context_turns = [m for m in context_turns if m["role"] == "user"][-1:] if followup else []
        if (guidance == STORY_GUESS and len(turns) >= 3 and turns[-3]["role"] == "user"
                and turns[-2]["role"] == "assistant" and isinstance(turns[-2]["content"], str)
                and discovery_question(turns[-3]["content"],
                                       strip_history_age_prefix(turns[-2]["content"]))):
            context_turns = [turns[-3]]
        if guidance == STORY_REVEAL:
            latest = "Their ending, in their own words: " + json.dumps(latest)
    if guidance in (OUTCOME_GUIDANCE, IMAGINED_TRIAL_GUIDANCE):
        update = strip_history_age_prefix(latest).strip()
        reports = reported_trial_sentences(update)
        # Give the writer a stopping point. An earlier proposal in system context
        # can otherwise read like the next thing someone did about the problem.
        if guidance == OUTCOME_GUIDANCE:
            endpoint = outcome_endpoint(update, reports)
        result_details = [] if endpoint else separate_trial_result(reports)
        background = outcome_background(after, include_action=(
            guidance == OUTCOME_GUIDANCE and not result_details and not endpoint))
        if background is None:
            return ""
        after, own_offer = background
        context_turns = []
        if guidance == OUTCOME_GUIDANCE:
            if not reports:
                return ""
            latest = "Their update: " + json.dumps(update)
            if result_details:
                reports = result_details
                latest = "What they reported about the result: " + json.dumps(" ".join(reports))
                contract += (" A reason they give belongs to their account. A time or quantity "
                             "on its own has no comparison. If they haven't said how they "
                             "feel about it, an interested question can fit.")
            elif endpoint:
                latest += "\nWhere their account stops: " + json.dumps(endpoint)
                contract = (
                    'What did the outcome cost or prevent? Return {"focus":"the affected '
                    'thing, copied exactly including the article, or null",'
                    '"reaction":"wince|relief|notice|overlooked","include_previous":false}. '
                    'A setback can sting (wince) or be something I missed (overlooked). '
                    'Use relief for good news and notice for neutral observations. '
                    'Include the earlier observation only if both are important.')
                if own_offer:
                    latest += "\nThis was my suggestion. Did I miss something?"
            elif len(reports) == 1:
                contract += " Stay with the effort or benefit actually reported. No silver lining."
            if not result_details:
                contract += (" You may own a drawback you overlooked." if own_offer else
                             " They did the work. Take no credit.")
        else:
            latest = "Their imaginary scene: " + json.dumps(update)
    if guidance == RESULT_NEWS_GUIDANCE:
        report = strip_history_age_prefix(latest).strip()
        # A previous user message can name the occasion. Our guesses cannot.
        context_turns = [m for m in context_turns if m["role"] == "user"][-1:]
        if context_turns and isinstance(context_turns[0]["content"], str) and result_news(
                strip_history_age_prefix(context_turns[0]["content"])):
            context_turns = []
        if (news := result_news(report)) and news["worry"]:
            contract = (
                'Return {"quote":"copy their entire latest message verbatim",'
                '"reply":"one or two short sentences"}. React to the result '
                'and their feeling. Name the specific occasion when known. '
                'Only speak for yourself. No backstory, assumptions about effort, '
                'predictions, advice, questions or tags.'
            )
        elif stated_plan(report):
            contract = (
                'Return {"quote":"copy their entire latest message verbatim",'
                '"noticed":"copy their plan verbatim or null",'
                '"reply":"your delighted reaction in under twelve words",'
                '"alternative":"brief congratulations without details"}. '
                'Speak to them. You can echo their plan in their words, changing I to you. '
                'Keep it in the future. No shared actions, predictions, advice or tags.'
            )
        elif shared_result_detail(report):
            contract = (
                'Return {"quote":"copy their entire latest message verbatim",'
                '"noticed":"copy the words about being together or null",'
                '"reply":"your delight for them in under twelve words",'
                '"alternative":"brief congratulations without details"}. '
                'Speak to them as a group. You can love that they shared this moment '
                'without explaining who did what. No guesses about roles, feelings, '
                'effort or plans. No predictions, questions or tags.'
            )
        contract += " " + RESULT_ROLES
        latest = "Their latest news: " + json.dumps(report, ensure_ascii=False)
    if guidance == CHANGE_NEWS_GUIDANCE:
        report = strip_history_age_prefix(latest).strip()
        # Earlier interests can identify an option they raised. Relief alone needn't revive one.
        context_turns = ([m for m in context_turns if m["role"] == "user"][-1:]
                         if NEW_OPTION_ENDING.search(report) else [])
        if update_news := adjacent_status(report):
            background = news_background(report, update_news)
            latest = (f"New update: {json.dumps(update_news)}\n"
                      "They are telling you the status of an event. What does the news itself "
                      "mean to you? Only their own report of taking part puts them there.")
            if background:
                latest = f"Earlier detail: {json.dumps(background)}\n" + latest
            report = update_news
            action = reported_action(report)
            if detail := action or bare_status_text(report):
                latest += f"\nTheir detail, addressed to them: {json.dumps(detail)}"
                last = next((m["content"] for m in reversed(turns[:-1]) if m["role"] == "assistant"
                             and isinstance(m.get("content"), str)), "")
                if last:
                    opening = strip_history_age_prefix(last).partition("\n")[0][:60]
                    latest += f"\nYour most recent opening: {json.dumps(opening)}"
                if action:
                    contract = ('Return {"quote":"copy one entire update sentence","reply":"one '
                                'short spoken reaction","image":"short noun phrase"}. What does '
                                'the sound, shape or movement they described bring to mind? Use '
                                'a concrete image of your own, or null if nothing comes to mind.')
                else:
                    contract = ('Return {"quote":"copy the entire New update","reply":"one '
                                'short reaction","alternative":"another way to respond"}. You can '
                                'simply welcome the news or ask how they heard or feel about it. '
                                'Speak in your own words. Their presence and plans are open.')
        else:
            latest = (f"Their news: {json.dumps(report)}\n"
                      "If they take no further action, what is still worth welcoming? "
                      "Respond to that detail in one short sentence.")
    if guidance == RITUAL_VIEW_GUIDANCE:
        previous = sources[-2] if len(sources) >= 2 else ""
        prior = strip_history_age_prefix(previous) if isinstance(previous, str) else ""
        update, _ = routine_change_report(latest, prior)
        if not update:
            return ""
        context_turns = []
        status_clauses = ritual_status_clauses(update)
        latest = (f"Their update: {json.dumps(update)}\n"
                  f"What they say about the activity: {json.dumps(status_clauses)}\n"
                  "What do you think of that change?")
        if re.search(r"\b(?:cost|saving|save|estimate|quote|refund|price|cheaper|rent|"
                     r"paid|euros?|dollars?|pounds?)\b", update, re.I):
            latest += ("\nDistinguish a possible price, a reduced cost and money received. "
                       "Which did they report? Respond to just that financial detail or "
                       "the ritual itself. Leave out schedules, plans, imagined uses for "
                       "purchases and what they might do with the difference.")
            if re.search(r"\b(?:estimate[d]?|quote[d]?|might|could|projected)\b", update, re.I):
                latest += ("\nIf mentioning a projected benefit, explicitly name it as "
                           "an estimate or possibility in your reply. React to the prospect "
                           "alone without assuming spare money.")
        if re.search(r"\b(?:have|has) (?:enough |no )?time to\b", update, re.I):
            latest += ("\nWhat would still be true if they never took up the alternative? "
                       "React to that. If you choose to discuss an option they haven't taken "
                       "up, frame it as 'if you decide to ...'.")
    if guidance == MISSED_GUIDANCE:
        pair = anticipated_pleasure(latest, (
            strip_history_age_prefix(m["content"]) for m in reversed(context_turns[-5:])
            if m["role"] == "assistant" and isinstance(m["content"], str)))
        if not pair:
            return ""
        context_turns = []
        anticipated, occasion = pair
        latest = (f"Beforehand you said: {json.dumps(anticipated)}\n"
                  f"Now they say: {json.dumps(latest)}")
    if guidance in (PREPARATION, QUIET_OUTCOME, REVISED_EFFECT):
        context_turns = []
    if guidance == curiosity_premise.INVITED:
        # A previous speculative question is not evidence for the next one.
        context_turns = [m for m in context_turns if m["role"] == "user"]
    if guidance in (curiosity_premise.UNKNOWN, curiosity_premise.DETAIL):
        # A bare unknown supplies no confirmation, and a fresh description
        # stands on its own without our earlier interpretation.
        if context_turns and context_turns[-1]["role"] == "assistant":
            context_turns = context_turns[:-1]
    if guidance == CLUE_GUIDANCE:
        clue_questions, clue_news, clue_list = clue_input(latest, before + after)
        if not clue_questions:
            return ""
        if not clue_news:
            return clue_reply({}, clue_questions, [])
        context_turns = []
        numbered = "\n".join(f"{i}. {s}" for i, s in enumerate(clue_news, 1))
        latest = f"Old questions: {clue_list}\nNew account:\n{numbered}"
    if guidance == PURPOSE_GUIDANCE:
        context_turns = []
        account = re.split(r"(?<=[.!])\s+|\n+", strip_history_age_prefix(latest).strip())
        update = account.pop()
        recent = [strip_history_age_prefix(s) for s in reversed(sources[:-1][-5:])
                  if isinstance(s, str)]
        aim = story_purpose(update, [" ".join(account), *recent])
        latest = "NEWS: " + json.dumps(update, ensure_ascii=False)
        if aim:
            latest = "My original aim was to " + aim + ".\n" + latest
            contract = purpose_contract(update)
    if guidance == WIN_GUIDANCE:
        context_turns = []
        latest = "They were rooting for the winner. Their news: " + json.dumps(latest)
    if guidance == FALLBACK_GUIDANCE:
        followup = not fallback_offer(latest)
        worry_turn = turns[-4:-3] if followup else turns[-2:-1]
        if (not worry_turn or worry_turn[0]["role"] != "assistant"
                or not isinstance(worry_turn[0]["content"], str)):
            return ""
        # Put the two original observations together for the comparison. Her
        # intervening reaction can contain guesses about what the offer achieves.
        worry = strip_history_age_prefix(worry_turn[0]["content"])
        offer_text = sources[-2] if followup and len(sources) >= 2 else latest
        report = strip_history_age_prefix(offer_text) if isinstance(offer_text, str) else ""
        offer = fallback_offer(report)
        if not offer or offer not in report:
            return ""
        context_turns = []
        question = "\nThey now ask: " + latest if followup else ""
        qualified_offer = qualified_fallback(report)
        if qualified_offer:
            contract = (
                'What does the proposal depend on? Read the surrounding details about that '
                'prerequisite. Return JSON with quote (exact words about the prerequisite), '
                'reason (what happened to it), available (is the prerequisite secured? '
                'true for confirmed, false for lost, null for undecided), and reassured '
                '(does knowing this ease my original worry at all? boolean).'
            )
            preceding, _, following = report.partition(offer)
            latest = (f"My worry: {json.dumps(worry)}\n"
                      f"Earlier in their message: {json.dumps(preceding.strip())}\n"
                      f"The proposed option: {json.dumps(offer)}\n"
                      f"What they added: {json.dumps(following.strip())}")
        else:
            latest = f"Aiko said: {json.dumps(worry)}\nTheir offer: {json.dumps(report)}" + question
    if outlook_followup:
        # Her response to an update isn't fresh evidence of what was tested.
        context_turns = context_turns[:-1]
    if supplied_cases:
        # Read just the criterion against the supplied observations. The colour or
        # shape of a symbol is immaterial to which described item qualifies.
        context_turns = [{"role": "user", "content": "My criterion: " + rule}]
        observations = re.sub(r"\bwhich\b[^?!.]*\?\s*$", "", latest, flags=re.I).strip()
        if has_exception:
            # Their exception may name the mark rather than the condition.
            # Keep that connection and the question, without earlier model guesses.
            context_turns = [{"role": "user", "content": prior}]
            latest += " Apply the exception even when the ordinary rule would give the mark."
        else:
            latest = observations + " Which meets my criterion?"
    if guidance == TEACHING_GUIDANCE and not teaching_retry:
        # On a new convention her own earlier suggestions are not evidence about
        # the speaker. On a retry she still needs to see which example they corrected.
        context_turns = [m for m in context_turns if m["role"] == "user"]
    if guidance == ROUTINE_UPDATE_GUIDANCE:
        # Their new arrangement answers the last conversational turn. Repeating
        # the original proposal here repeatedly lent its schedule to the replacement.
        context_turns = [m for m in turns[-2:-1] if m["role"] == "assistant"]
    if guidance == OFFER_GUIDANCE:
        contract = playful_offer_contract(strip_history_age_prefix(latest)) or contract
    if guidance == SERIOUS_PIVOT_GUIDANCE:
        previous = sources[-2] if len(sources) > 1 and isinstance(sources[-2], str) else ""
        if literal := literal_prompt(strip_history_age_prefix(latest),
                                     strip_history_age_prefix(previous)):
            context_turns = []
            latest, contract = literal
            sources = [latest]
    if guidance == SHARED_CHECK_GUIDANCE:
        # Aiko's earlier suggestions cannot establish what the speaker did.
        context_turns = [m for m in reversed(context_turns) if m["role"] == "user"]
        partner_terms = partner_subject(strip_history_age_prefix(latest))
        if partner_terms:
            context_turns = [m for m in context_turns if isinstance(m["content"], str)
                             and partner_terms & terms(strip_history_age_prefix(m["content"]))]
    if guidance == COUNTED_GUESS:
        clues = (counted_clue(strip_history_age_prefix(s)) for s in reversed(sources[-3:])
                 if isinstance(s, str))
        current_clue = next(filter(None, clues), None)
        if not current_clue:
            return ""
        # A previous request for a nudge has expired. Use the actual clue
        # without the old instructions or any guesses from the first puzzle.
        context_turns = []
        latest = (f"Find a {current_clue[1]}-letter word for this crossword "
                  + current_clue[0])
    if guidance == reference_reply.EDITION_GUIDE and found:
        if any(marker in before + after for marker in (
                reference_reply.REFERENCE_GAP, "From your notes:", "domain=external;")):
            return ""
        if not catalogue_cards:
            return reference_reply.edition_reply(None, (), "")
    if len(contract) + 2 > len(found):
        return ""
    material, context = latest, after
    if contract == social_response.DURATION:
        material = social_response.duration_account(latest)
    if guidance == independent_association.GUIDE and contract == independent_association.OVERLAP:
        context, material = independent_association.adjacent_observations(after, latest)
        context_turns = []
    prompt = [{**head, "content": before + context}, *context_turns,
              {**turns[-1], "content": material + "\n\n" + contract}]
    result = _read_json(client, prompt, model, options, stop_event)
    if stop_event.is_set():
        return ""
    if guidance == TRIAL_REFLECTION:
        if len(turns) < 2 or turns[-2].get("role") != "assistant":
            return ""
        return trial_reflection(result, strip_history_age_prefix(turns[-2]["content"]))
    if guidance == reference_reply.EDITION_GUIDE:
        return reference_reply.edition_reply(result, catalogue_cards, before + after)
    if guidance == painting_choice.GUIDE:
        return painting_choice.reply(result, catalogue_cards)
    if guidance == work_choice.GUIDE:
        return work_choice.reply(result, catalogue_cards)
    if guidance == music_choice.GUIDE:
        return music_choice.reply(result, catalogue_cards)
    if guidance == RECALLED_CREDIT:
        return recalled_credit_reply(result, accounts, request)
    if guidance == ALTERNATIVE_GUIDANCE:
        result = contribution_source(result, contract, sources)
        if ungrounded_limit(result, sources):
            return "I don't have a suggestion I'm sure would respect that limit."
    if guidance == curiosity_premise.UNKNOWN:
        return curiosity_premise.acknowledgment(result, contract)
    if guidance in (curiosity_premise.DETAIL, social_response.GUIDE, social_response.WORK_GUIDE):
        if not isinstance(result, dict):
            return ""
        lines = [curiosity_premise.acknowledgment({"reply": result.get(key)}, contract)
                 for key in ("reply", "alternative")]
        return news_line({"reply": lines[0], "alternative": lines[1]}, context_turns, latest)
    if guidance == curiosity_premise.INVITED:
        return curiosity_premise.invited_reply(
            result, [strip_history_age_prefix(m["content"]) for m in context_turns
                     if isinstance(m.get("content"), str)])
    if guidance == CLUE_GUIDANCE:
        return clue_reply(result, clue_questions, clue_news)
    if guidance == READING:
        return impression_reply(result, detail)
    if guidance == independent_association.NOTICE:
        return independent_association.notice_reply(result, observation=latest)
    if guidance == independent_association.GUIDE:
        if not echoes:
            return personal_association.association_reply(result, [], unsolicited=True)
        observation = strip_history_age_prefix(latest)
        line = independent_association.reply(result, echoes, observation)
        if line or not isinstance(result, dict):
            return line or "I can picture that."
        # The model sometimes writes the comparison into both alternatives.
        # Recover once from the observation alone, without the candidates,
        # the failed draft or the earlier dialogue. Never retry transport failures.
        tail = after.lstrip().partition("\n")[2]
        local_prompt = [{**head, "content": before + tail},
                        {**turns[-1], "content": latest + "\n\n"
                         + independent_association.LOCAL_ONLY}]
        local = _read_json(client, local_prompt, model, options, stop_event)
        if stop_event.is_set():
            return ""
        only = {"local": local.get("local")} if isinstance(local, dict) else {}
        return independent_association.reply(only, echoes, observation) or "I can picture that."
    if guidance in (personal_association.GUIDANCE, personal_association.OBSERVATION):
        return personal_association.association_reply(
            result, accounts, unsolicited=guidance == personal_association.OBSERVATION)
    if guidance in (UPDATE_GUIDE, SEPARATE_NEWS, REPEAT_REASON):
        choice = result if isinstance(result, dict) else {}
        if isinstance(choice.get("reply"), str):
            choice["reply"] = strip_all_meta_tags(choice["reply"])
        if guidance != UPDATE_GUIDE:
            return feeling_line(choice, recent) or "Oh, I see."
        return update.respond(choice, recent)
    if guidance == COUNTED_GUESS:
        return puzzle_guess(result, current_clue[1])
    if endpoint:
        choices = result if isinstance(result, dict) else {}
        previous = (preceding_observation(update, reports, endpoint)
                    if choices.get("include_previous") is True else "")
        return acknowledge_endpoint(endpoint, choices.get("reaction"), own_offer=own_offer,
                                    focus=choices.get("focus"), previous=previous)
    if album_question:
        return grounded_album_reply(guidance, result, evidence if result is not None else ())
    if guidance == HINT_GUIDANCE:
        return first_letter(result)
    if guidance == CALLBACK_GUIDANCE:
        return personal_callback_reply(result if isinstance(result, dict) else {},
                                       [head, *turns[:-1]], question=turns[-1]["content"])
    if guidance == CHECK_CHOICE:
        return check_reply(result if isinstance(result, dict) else {},
                           strip_history_age_prefix(latest))
    if guidance in (SHARED_PAST_GUIDANCE, SHARED_CHECK_GUIDANCE):
        # The question itself may suggest the wrong partner. Keep the original
        # speaker's perspective even if the model offers a rewritten answer.
        checking = guidance == SHARED_CHECK_GUIDANCE
        reading = result if isinstance(result, dict) else {}
        expected = "relevant" if checking else "happened"
        quote = reading.get("quote") if reading.get("status") == expected else None
        if isinstance(quote, str):
            # Compare the same sentence even when the reader copied its age label.
            quote = strip_history_age_prefix(quote)
        if checking and partner_terms is not None and not names_partner(quote, partner_terms):
            quote = None
        if isinstance(quote, str) and quote.strip() and "?" not in quote:
            reply = report_reply({"quote": quote, "value": quote}, turns[:-1], before + after)
            if reply:
                return reply
        if checking:
            return "I can't tell from what I remember."
        return clarification_question("[[clarify:reference]]")
    if not isinstance(result, dict):
        return ""
    if guidance in (MILESTONE, OCCASION):
        return activity_reply(result, strip_history_age_prefix(latest), goal=guidance == MILESTONE)
    if guidance == shared_creation.JOINT_LINES:
        return shared_creation.joint_lines(result)
    if (guidance == REVISION_GUIDANCE and condition and result.get("weight") == "weaker"
            and isinstance(cite := result.get("quote"), str)
            and condition[1].strip().casefold() in cite.casefold()
            and cite.strip().casefold() in condition[0].casefold()
            and not re.search(r"[\[\]<>]", condition[0])):
        # A stray tag in the free-form draft cannot undo a verified weight and source.
        clause = condition[0][0].lower() + condition[0][1:].rstrip(".!?")
        response = (f"Knowing that {clause} makes me less sure. I'd want to see how the two "
                    "compare on equal terms before putting it down to my first explanation.")
        lead = strip_history_age_prefix(latest).strip().split(condition[0], 1)
        if ("keep_personal" in contract and result.get("keep_personal") is True
                and len(lead) == 2 and not lead[0].strip(" ,")
                and not re.search(r"[.!;]", lead[1].strip(" .!"))):
            prior = next((m["content"] for m in reversed(turns[:-1])
                          if m["role"] == "assistant"), "")
            if (isinstance(prior, str) and (own := _OWN_REASON.search(prior))
                    and not re.search(r"[\[\]<>]", own[1])):
                response += " " + own[1] + "."
        return response
    if guidance == QUIET_OUTCOME:
        return quiet_outcome_reply(result)
    if guidance == SHORTCUT_VIEW:
        return shortcut_view_reply(result, after)
    if guidance in (PREPARATION, REVISED_EFFECT):
        if isinstance(result.get("reply"), str):
            result["reply"] = strip_all_meta_tags(result["reply"])
        return preparation_reply(result, after, latest, revision=guidance == REVISED_EFFECT)
    if guidance in ASSOCIATION_CONTRACTS:
        reply = result.get("reply")
        if isinstance(reply, str):
            reply = strip_all_meta_tags(reply).strip()
        if (isinstance(reply, str) and 1 <= len(reply.strip()) <= 700
                and not re.search(r"\[\[|\]\]|[<>]", reply)):
            if guidance == SEPARATE_FEELING:
                return " ".join(filter(None, (report_quote, reply, UNKNOWN_FEELING)))
            return reply.strip()
        return ""
    if guidance == BOARD_OFFER:
        return invitation_reply(result)
    if guidance in (INVITE_GUIDANCE, OPTIONAL_GUIDANCE, ORIGIN_GUIDANCE):
        earlier = (strip_history_age_prefix(m["content"]) for m in turns[:-1]
                   if m["role"] == "assistant" and isinstance(m.get("content"), str))
        return curiosity_reply(result, guidance=guidance,
                               user_text=latest, earlier=earlier)
    if guidance == CONNECTION_GUIDANCE:
        return connection_reply(result, turns[:-1], before + after, latest)
    if guidance == REPORT_GUIDANCE:
        if result.get("status") == "ambiguous":
            ids = result.get("ids")
            if count == 2 and isinstance(ids, list) and len(ids) == 2 and ids[0] != ids[1]:
                # The two original statements can show a correction or distinguish
                # two examples without the model having to decide between them.
                pair = report_reply(dict(result, status="supported"), turns[:-1], before + after)
                if pair:
                    return pair
            return clarification_question("[[clarify:reference]]")
        if result.get("status") == "missing":
            result = {"value": None}
        return report_reply(result, turns[:-1], before + after)
    if guidance == ITEM_OWNERSHIP:
        return ownership_reply(result, sources)
    if guidance in (HELP_GOAL_GUIDANCE, SINGLE_PICK_GUIDANCE, ANSWER_ONLY_GUIDANCE):
        need = {HELP_GOAL_GUIDANCE: "goal", SINGLE_PICK_GUIDANCE: "detail",
                ANSWER_ONLY_GUIDANCE: "reference"}[guidance]
        if result.get("need") == need:
            return clarification_question(f"[[clarify:{need}]]")
        reply = result.get("reply")
        if guidance == ANSWER_ONLY_GUIDANCE:
            if type(reply) is int:
                return str(reply)
            # A comparison sign may be part of a formula. Reject embedded
            # directives without clipping the expression or its units.
            if isinstance(reply, str) and not re.search(r"\[\[|\]\]|</?[a-zA-Z][^>]*>", reply):
                return reply.strip()
            return ""
        if isinstance(reply, str) and not re.search(r"\[\[|\]\]|[<>]", reply):
            return reply.strip()
        return ""
    if guidance == WALK_INVITE:
        invitation = result.get("invitation")
        if isinstance(invitation, str) and re.fullmatch(r"Can you find [^.!?\n\[\]]{4,155}\?",
                                                       invitation.strip(), re.I):
            return invitation.strip()
        return ""
    if guidance == OFFER_GUIDANCE:
        return hypothetical_offer(result)
    if guidance == PLAYFUL_RULE_GUIDANCE:
        if rate and isinstance(result.get("rate"), str):
            return f"That’s {rate[1]}."
        line = result.get("reply")
        if isinstance(line, str):
            line = strip_all_meta_tags(line).strip()
            if line and len(line) <= 350 and "[[" not in line:
                return line
    if guidance == SHARED_CREDIT:
        # A guessed name in the question is not evidence that the person made it.
        sources = [span for s in sources if isinstance(s, str)
                   for span in re.split(r"(?<=[.!?])\s+", strip_history_age_prefix(s))
                   if not span.rstrip().endswith("?")]
        if "quote" in result and result["quote"] is None:
            return "" if has_possible_credit(sources) else "You haven't mentioned who made it."
    if passages:
        return grounded_taste_pick(result, passages, after)
    if names:
        return personal_pick(result, names)
    quote, reply = result.get("quote"), result.get("reply")
    if guidance == PLAY and (not isinstance(quote, str) or task not in quote):
        return ""
    if guidance == IMPROV and isinstance(reply, str):
        reply = improv_line(reply)
    if guidance == VERSION_GUIDE and isinstance(reply, str):
        quote = sources[0]
        reply = continue_version(quote, strip_all_meta_tags(reply))
    if guidance == ALTERNATIVE_GUIDANCE:
        reply = alternative_reply(result, contract, sources=limit_sources)
    if guidance == CHANGE_NEWS_GUIDANCE and update_news:
        reply = announcement_reaction(result, turns[:-1], report)
    if guidance == RESULT_NEWS_GUIDANCE:
        # A model can copy a JSON field description instead of drafting a
        # reaction. Never let a fresher opening make that placeholder win.
        for key in ("reply", "alternative"):
            draft = result.get(key)
            if isinstance(draft, str) and f'":"{draft.strip().casefold()}"' in contract.casefold():
                result[key] = None
        if result.get("reply") is None:
            result["reply"] = result.pop("alternative", None)
        history = [m for m in turns[:-1] if m["role"] == "assistant"][-3:]
        reply = news_line(result, history + context_turns, report,
                          prefer_brief=skip_news_details(report))
        if isinstance(quote, str) and quote == json.dumps(report, ensure_ascii=False):
            quote = report
    if guidance == CONSTRAINED_CHOICE_GUIDANCE and quote in (None, "null") and "quote" in result:
        if reply == "[[clarify:time]]" and re.search(r"\bin time for\b", latest, re.I):
            return "What time do you need to be there?"
    if (comparison and isinstance(quote, str)
            and comparison.source in quote and quote in prior):
        if not comparison.fits:
            return f"Neither time makes it {comparison.source}."
        if len(comparison.fits) == 1:
            return f"Only the {comparison.fits[0]} option makes it {comparison.source}."
    if guidance == PRACTICAL_CHECK_GUIDANCE and result.get("basis") in (
        "specific clue", "comparison requested",
    ):
        comparison = result.get("comparison")
        if isinstance(comparison, str) and comparison.strip() and isinstance(reply, str):
            reply = f"{reply.strip()} {comparison.strip()}"
    if guidance == FALLBACK_GUIDANCE and qualified_offer:
        reply = fallback_reaction(result, followup)
    if timed_mark:
        scene = result.get("scene")
        if "scene" not in result:
            return ""
        if scene is None:
            reply = f'I’d read the mark as “{rule}”.'
        elif (isinstance(scene, str) and 1 <= len(scene.split()) <= 14
              and not re.search(r"[.!?\n<>\[\]]", scene)):
            reply = f'Imagine {scene.strip()}. I’d use {timed_mark} there to mean “{rule}”.'
        else:
            return ""
    if isinstance(reply, str) and (guidance in (
        CHOICE_GUIDANCE, LIMIT_GUIDANCE, ALTERNATIVE_GUIDANCE, VERSION_GUIDE, IMPROV, LEAVE, DUET,
        PLAY, PLAY_SHIFT,
        MISSED_GUIDANCE, PRACTICAL_FIRST, PRACTICAL_CHECK_GUIDANCE, RITUAL_VIEW_GUIDANCE,
        CHANGE_NEWS_GUIDANCE, RESULT_NEWS_GUIDANCE,
        OUTCOME_GUIDANCE, IMAGINED_TRIAL_GUIDANCE,
        SHARED_NEWS, SHARED_CREDIT, PLANNED_ITEM, NAMESAKE_NEWS,
        STORY_PAUSE, STORY_GUESS, STORY_REVEAL, PURPOSE_GUIDANCE, REVISION_GUIDANCE,
    ) or requested_pick):
        reply = strip_all_meta_tags(reply)
    elif isinstance(reply, str) and (
        supplied_cases or guidance in (WIN_GUIDANCE, EXAMPLE_GUIDANCE, ARGUMENT_GUIDANCE)
    ):
        reply = strip_all_reaction_tags(reply)
    if not isinstance(reply, str) or not 1 <= len(reply.strip()) <= 700 or "[[" in reply:
        return ""
    if guidance in (UNANSWERED_CHOICE_GUIDANCE, IMPROV, LEAVE, DUET):
        return reply.strip()
    if guidance == ARGUMENT_GUIDANCE:
        basis = result.get("basis")
        prior = next((m["content"] for m in reversed(turns[:-1]) if m["role"] == "assistant"), "")
        if (not isinstance(prior, str) or not isinstance(basis, str)
                or len(basis.strip()) < 3 or basis.strip() not in prior):
            return ""
        if requested_pick and demand and quote == demand:
            # An echo of the requested alternative supplies no new reason.
            quote = None
        if requested_pick and (pressure != (quote is None)):
            return ""
        if quote is None and "quote" in result and not variation:
            if requested_pick and pressure and isinstance(pick := result.get("pick"), str):
                # If she kept the same choice under pressure, her own earlier reason
                # suffices. Don't turn giving someone a say into knowing how they felt.
                prior_line = strip_history_age_prefix(prior)
                action = re.fullmatch(r"I(?:['’]d| would) ([a-z]+) because ([^.!?]{3,170})[.!]?",
                                      prior_line, re.I)
                group_feeling = re.search(r"\b(?:everyone|everybody|people|members|they) "
                                          r"(?:(?:would|will|can|all) )?(?:feel|feels|felt)\b",
                                          reply, re.I)
                if action and group_feeling:
                    verb = action[1].casefold()
                    forms = {verb, verb + "ing", verb.removesuffix("e") + "ing"}
                    if pick.strip().casefold() in forms:
                        return prior_line.rstrip(".!") + "."
                was = re.fullmatch(r"I (?:prefer|favor|like) ([^.!?]{1,60}) because "
                                   r"([^.!?]{3,170})[.!]?", prior_line, re.I)
                names_prior = was and re.match(
                    r"I(?:'d| would)? (?:still )?(?:lean toward|prefer|like|pick|choose|"
                    r"stick with) " + re.escape(was[1]) + r"\b", reply, re.I)
                if (was and (names_prior or terms(pick) & terms(was[1])) and basis.strip() in was[2]
                        and not re.search(r"[\[\]<>]", was[0])
                        and re.search(r"\b(?:feel(?:s)?|felt|motivat\w*|engage\w*|"
                                      r"enthusias\w*)\b", reply, re.I)):
                    return f"I'd stick with {was[1]} because {was[2]}."
            return reply.strip()
    if quote is None:
        if (guidance == CONSTRAINED_CHOICE_GUIDANCE and "quote" in result
                and re.fullmatch(r"[^.!?\n]{4,180}\?", reply.strip())):
            return reply.strip()
        if (guidance == IMPRESSION_GUIDANCE and not works and "quote" in result
                and reply.strip().endswith("?")
                and re.search(r"\b(?:see|read|hear|send|share|paste|show)\b", reply, re.I)):
            return reply.strip()
        return ""
    if (guidance == IMPRESSION_GUIDANCE and not works and isinstance(quote, str)
            and _VOTE_ONLY.fullmatch(quote.strip())):
        if (len(turns) == 1 and quote.strip() in latest
                and re.search(r"\b(?:drafts?|openings?)\b", latest, re.I)):
            return "Can I read both before I pick?"
        return ""
    if guidance == TEACHING_GUIDANCE:
        if supplied_cases:
            case = result.get("case")
            has_candidate = isinstance(case, str) and case.strip() and re.search(
                r"(?<!\w)" + re.escape(case.strip()) + r"(?!\w)", observations, re.I)
            asks_for_detail = "case" in result and case is None and "?" in reply
            exclusion = result.get("exclusion")
            cited_exception = (isinstance(exclusion, str) and len(exclusion.strip()) >= 4
                               and exclusion.strip() in observations)
            supported = has_candidate
            if has_exception:
                supported = (cited_exception and "case" in result
                             and (case is None or has_candidate))
            if not (asks_for_detail or supported):
                # Falling back to unconstrained chat can revive an invented candidate.
                # The speaker's rule still has to pass the source check below.
                reply = f'Which of them, if either, fits “{rule}”?'
        if "personal" not in result and not supplied_cases:
            return ""
        personal = result.get("personal")
        if personal is not None and (
            not isinstance(personal, str) or not 3 <= len(personal.strip()) <= 300
            or not any(isinstance(s, str) and personal.strip() in s for s in sources)
        ):
            return ""
        # The router admits either the convention itself or an immediate retry.
        # Stored history can carry an age prefix, so keep its original wording here.
        sources = sources[-2:-1] if teaching_retry else sources[-1:]
    if guidance == REVISION_GUIDANCE:
        if isinstance(quote, str) and quote.rstrip().endswith("?"):
            return ""
        statement, _, request = strip_history_age_prefix(latest).strip().partition(". ")
        report = re.sub(r"^(?:oh|actually)[, ]+", "", statement, flags=re.I)
        if (re.match(r"(?:do you still|which|how (?:good|strong|convincing|reliable) "
                     r"is (?:that |this |the )?evidence)\b", request, re.I)
                and isinstance(quote, str) and quote.strip().rstrip(".!").casefold()
                in statement.casefold()
                and len(quote.strip()) >= 3 and not re.search(r"[<>\[\]]", report)):
            if re.fullmatch(r"both [\w -]{1,60} (?:were free|cost nothing|"
                            r"(?:had|got|received|cost) the "
                            r"same [\w -]{1,40})[.!]?", report, re.I):
                return ("That was the same for both, so it doesn't explain the difference. "
                        "I'd want another comparison before saying what caused it.")
            if re.fullmatch(r"both [\w -]{1,45} (?:had|offered|received) "
                            r"(?:free (?:samples?|trials?|demonstrations?)|a discount|"
                            r"a demonstration)", report, re.I):
                return ("That was available for both. This one result doesn't tell me "
                        "which people generally prefer.")
            if re.fullmatch(r"I (?:personally )?prefer [\w '-]{2,45}[.!]?", report, re.I):
                return ("I'd take your preference into account for us. It doesn't tell me "
                        "why anyone else chose as they did.")
        sources = [latest]
    elif guidance == PURPOSE_GUIDANCE:
        sources = [update]
    elif requested_pick:
        # The request to choose cannot itself support a new consideration.
        sources = [claim]
    elif guidance in (ARGUMENT_GUIDANCE, EXAMPLE_GUIDANCE, ROUTINE_UPDATE_GUIDANCE,
                      TASTE_PICK_GUIDANCE, WIN_GUIDANCE, PRACTICAL_FIRST, IMAGINED_TRIAL_GUIDANCE,
                      STORY_PAUSE, STORY_REVEAL):
        sources = [turns[-1]["content"]]
    elif guidance == OUTCOME_GUIDANCE:
        allowed = {s.rstrip(".!?") for s in reports}
        if not isinstance(quote, str) or any(
            s.rstrip(".!?") not in allowed for s in re.split(r"(?<=[.!?])\s+", quote.strip())
        ):
            return ""
        sources = [update]
    elif guidance == STORY_GUESS:
        sources = [m["content"] for m in context_turns] + [turns[-1]["content"]]
    elif guidance == MISSED_GUIDANCE:
        share_hope = result.get("share_hope")
        if type(share_hope) is not bool:
            return ""
        if share_hope:
            reply = recall_anticipation(anticipated)
            if len(reply) > 700 or "[[" in reply or "<|" in reply:
                return ""
        # A full report can legitimately include both the practical update and
        # the missed event. The practical update on its own is not the basis.
        sources = [occasion]
        if isinstance(quote, str) and occasion in quote:
            sources = [turns[-1]["content"]]
    elif guidance == FALLBACK_GUIDANCE:
        # An adjacent statement can qualify or retract the offer. A question
        # about how it feels may suggest a result that nobody has established.
        statements = re.split(r"(?<=[.!?])\s+", report)
        sources = [offer, *(s for s in statements if not s.endswith("?"))]
        if all(not s.endswith("?") for s in statements):
            sources.append(report)
        if isinstance(quote, str) and quote[:1] == quote[-1:] == '"':
            quote = quote[1:-1]
    elif guidance == RESULT_NEWS_GUIDANCE:
        # A quote can stop before a separate reaction, never inside a condition.
        if not isinstance(quote, str) or not re.search(
            r"(?:^|(?<=[.!?])\s+)" + re.escape(quote.strip().rstrip(".!?"))
            + r"(?:[.!?]+(?=\s|$)|$)", report
        ):
            return ""
        sources = [report]
    elif guidance == CHANGE_NEWS_GUIDANCE:
        # A whole sentence preserves the speaker's modal and any attached qualification.
        sources = [report, *re.split(r"(?<=[.!?])\s+", report)]
        # A discourse marker can be omitted from a citation of the complete status.
        if (update_news and isinstance(quote, str) and (bare := bare_status_text(report))
                and quote.strip().rstrip(".!?").casefold() == bare.casefold()):
            quote = report
        if not isinstance(quote, str) or not any(
            quote.strip().rstrip(".!?") == s.rstrip(".!?") for s in sources
        ):
            return ""
    elif guidance == RITUAL_VIEW_GUIDANCE:
        if not cites_ritual_status(quote, update):
            return ""
        sources = [update]
    elif guidance in (SHARED_NEWS, PLANNED_ITEM, PRACTICAL_CHECK_GUIDANCE, FIELD_NOTE,
                      PLAY_SHIFT):
        sources = sources[-1:]
    elif guidance == MIXED_OUTLOOK:
        if latest.strip().endswith("?"):
            # The question itself can suggest a result. Only its preceding
            # statements or the earlier user report can substantiate that result.
            statements = re.split(r"(?<=[.!?])\s+", latest.strip())[:-1]
            sources = [*sources[-2:-1], *statements]
        else:
            sources = sources[-1:]
    elif len(works) == 2:
        sources = [next(group for group in m.groups() if group) for m in works]
        # The returned excerpt can itself include a pair of enclosing quotation marks.
        if isinstance(quote, str) and (wrapped := _QUOTED_WORK.fullmatch(quote.strip())):
            quote = next(group for group in wrapped.groups() if group)
    if not isinstance(quote, str) or not 3 <= len(quote.strip()) <= 300 or not any(
        isinstance(s, str) and quote.strip() in s for s in sources
    ):
        return ""
    if guidance == DATE_COMPARISON:
        first = result.get("first")
        if (not isinstance(first, str) or len(first.strip()) < 3
                or first.strip() not in sources[0].partition(quote.strip())[0]):
            return ""
    if guidance == SHARED_CREDIT and handoff_without_credit(quote):
        return "" if has_possible_credit(sources) else "You haven't mentioned who made it."
    return reply.strip()
