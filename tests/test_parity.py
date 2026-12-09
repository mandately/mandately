"""Outcome 3's parity table (STK-4505): each row of 11_ui_gaps.md section 2 and guards 5.7 and 5.8 beside the screen that
holds it, the source it had and the test that holds the two equal on the made week, with the difference named where one
stands; and the frames of five screens beside their commands' text on the same ledger. A file of its own: a shared file
names no screen (tests/test_admin.py `test_no_shared_file_names_a_screen`, STK-3927)."""
from __future__ import annotations

import datetime
import re
from pathlib import Path

import pytest

from mandately import cli
from mandately.cli import admin
from mandately.core import policy
from mandately.core.ledger import SQLiteLedger
from mandately.core import schedule as core_schedule
from stack_page import FOUND, HISTORY_CONTROL, _Frames, _shots, _slug, _word, made_weeks, scenario, scenario_files  # noqa: F401 - fixtures
from test_signin import current, multica, sign_in  # noqa: F401 - fixtures


# --- parity on real data (STK-4505, outcome 3's parity column; 15_app_docs_site_project.md "No surface retires before its
# parity rows are checked") ------------------------------------------------------------------------------------------
# Each row of 11_ui_gaps.md section 2 (2.1 to 2.118) and guards 5.7 and 5.8: the views that hold it, what it had before
# (`had`: the `mand` verb, the board word, the Grafana page or the ledger's own row), the tests that hold the screen's
# read equal to that source on the made week (tests/test_reads.py `make_history`, which every scenario reads:
# stack_page `made_weeks`) and the pinned rules, and where the two still differ, the difference named (`differs`). A
# row with no screen is `na` with why, as cli/admin.py VERB_SCREENS says it. The verbs, words and finding kinds a row
# covers are named, so the test below holds the table to the maps and the code: a verb or word the table lacks, a
# kind, number or section the code lost, or a proof test that is gone fails by name. Literals, as the maps are.
def _row(n: str, title: str, views: tuple[str, ...], had: str, proof: tuple[str, ...], verbs: tuple[str, ...] = (),
         words: tuple[str, ...] = (), kinds: tuple[str, ...] = (), differs: str = "", na: str = "") -> dict:
    return {"n": n, "title": title, "views": views, "had": had, "proof": proof, "verbs": verbs, "words": words,
            "kinds": kinds, "differs": differs, "na": na}


_T = {"settings": "screens/test_settings.py", "reports": "screens/test_reports.py", "overview": "screens/test_overview.py",
      "loops": "screens/test_loops.py", "issue": "screens/test_issue.py", "runner": "screens/test_runner.py",
      "inbox": "screens/test_inbox.py", "agents": "screens/test_agents.py", "record": "screens/test_record.py",
      "pulls": "screens/test_pulls.py", "ships": "screens/test_ships.py", "starting": "screens/test_starting.py",
      "incidents": "screens/test_incidents.py", "flowrules": "screens/test_flowrules.py",
      "integrations": "screens/test_integrations.py", "projects": "screens/test_projects.py",
      "spend": "screens/test_spend.py", "company": "screens/test_company.py", "admin": "test_admin.py",
      "kit": "test_ui_kit.py", "parity": "test_parity.py", "look": "screens/test_look.py"}
_REPORT_LINES = (f"{_T['reports']}::test_every_line_of_mand_report_and_mand_headline_on_the_recorded_week_has_its_row_with_the_same_value",)
_HEALTH_LINES = (f"{_T['overview']}::test_mand_healths_lines_equal_overviews_rows_on_the_made_week",
                 f"{_T['overview']}::test_every_finding_kind_has_its_line_and_one_action_on_overview")
_READY_JSON = (f"{_T['settings']}::test_each_piece_on_setup_check_equals_mand_ready_json",)
_ISSUE_ROWS = (f"{_T['issue']}::test_each_row_the_commands_and_the_engine_know_is_read_with_its_rule_and_file",)
_INBOX_WORDS = (f"{_T['inbox']}::test_each_reply_on_the_inbox_records_the_transition_its_board_word_records",
                f"{_T['inbox']}::test_the_parity_list_holds_every_reply_the_inbox_draws")
_ISSUE_WORDS = (f"{_T['issue']}::test_each_word_on_the_issue_page_records_the_transition_its_board_word_records",)
_LEVERS = (f"{_T['overview']}::test_overview_reads_each_board_scenario_with_its_headline_and_a_rule_on_every_row",
           f"{_T['admin']}::test_guard_5_8_every_board_word_has_its_control_or_is_board_only_with_why",
           f"{_T['parity']}::test_parity_each_lever_word_said_on_the_control_issue_reads_back_on_overviews_controls")
_CONTROLS = (f"{_T['overview']}::test_split_autorelease_and_pot_are_controls_each_naming_its_rule_and_the_file_it_stands_in_for",)
_LEDGER_ROWS = "its source is the ledger's own rows, which the page reads: the proof holds each reading to the row the engine wrote (WX-90 to WX-92), as no command prints it"
_CHECK_GAP = "the command prints a diff of the board against the files; the page's Push per agent and skill reads the same diff, held to the register and the holders on the made board; no test runs the command beside the page, so the owner's look covers it"
_GRAFANA = "the Grafana page is a link beside the part that draws the same numbers (cli/reports.py DASHBOARDS); its panels are not compared here, no Grafana runs in a test"
_RUNNER_FILES = (f"{_T['runner']}::test_zones_seats_boxes_and_each_runs_seat_are_read_from_their_files_and_the_ledger",)
_AGENTS_READ = (f"{_T['agents']}::test_the_agents_read_holds_the_register_routing_and_who_holds_each_skill",
                f"{_T['agents']}::test_agents_roles_and_skills_in_the_boards_four_scenarios")
_RECORD_KEPT = (f"{_T['record']}::test_the_chain_check_and_the_last_leak_check_read_as_kept_in_each_state",)
_EXPORT = (f"{_T['record']}::test_the_export_holds_the_four_files_mand_export_writes_and_the_agt_form",
           f"{_T['record']}::test_record_exports_the_signed_record_in_one_click_and_mand_verify_checks_the_download")
_TRAINS = (f"{_T['ships']}::test_every_train_and_place_equals_the_shippers_ship_rows_in_each_scenario",)
_SHIP_WORDS = (f"{_T['ships']}::test_a_failed_trains_rollback_is_kept_as_the_person_shown_at_once_and_refused_for_one_without_the_right",
               f"{_T['overview']}::test_a_ship_failed_heads_overview_and_its_word_is_kept_as_the_person_shown_at_once")
PARITY = (
    _row("2.1", "Set up a team: answer 8 questions, get the rules as a pull request", (), "mand init", (), verbs=("init",),
         na="terminal-only: `mand init` runs before any stack exists and writes the first rules, which then change on their screens (outcome 2)"),
    _row("2.2", "Check each piece of the setup in order and see the first one missing with its fix", ("area:setup-check",),
         "mand ready --json", (*_READY_JSON, f"{_T['settings']}::test_setup_check_reads_each_piece_in_mand_readys_order_with_the_first_missing_its_fix_and_rule"),
         verbs=("ready",)),
    _row("2.3", "Start, stop and see the stack", ("area:setup-check",), "mand up",
         (f"{_T['settings']}::test_the_stack_reads_each_service_up_stopped_or_waiting_by_its_rule",), verbs=("up", "start", "page"),
         differs="`mand up` and `mand start` stay in the terminal (they make the stack), and `mand page` is the stack's service that serves this page (STK-4709); the screen reads each service's beat as the watch keeps it (STK-4492), never the command's own lines"),
    _row("2.4", "Measure the team's history once, before watching; replace it", ("area:reports",), "mand baseline", _REPORT_LINES,
         verbs=("baseline",), differs="the baseline's window and numbers are the command's; Measure again is Not built yet (cli/admin.py NOT_BUILT measure-again, STK-4550), so replacing it stays the schedule's job"),
    _row("2.5", "See that the watch is running, its last pass, what it recorded and refused", ("area:overview", "area:loops"),
         "mand watch, health finding watch", (f"{_T['overview']}::test_the_bar_reads_the_watchs_last_pass_as_its_record_keeps_it",
                                               f"{_T['loops']}::test_the_watchs_job_reads_its_last_pass_from_what_the_watch_kept"),
         verbs=("watch",), kinds=("watch",)),
    _row("2.6", "Read a week against last week and the baseline", ("area:reports",), "mand report", _REPORT_LINES, verbs=("report",)),
    _row("2.7", "Know where the ledger is and how much it holds", ("area:setup-check", "area:record"), "mand ledger",
         (f"{_T['settings']}::test_setup_check_reads_the_ledger_as_mand_ledger_says_it_and_the_stack_from_what_it_keeps",
          f"{_T['record']}::test_keys_read_as_mand_ledger_kind_rotation_says"), verbs=("ledger", "ledger --kind")),
    _row("2.8", "The three headline numbers beside the baseline", ("area:reports", "area:overview"), "mand headline, Grafana headline",
         (*_REPORT_LINES, f"{_T['overview']}::test_overview_reads_each_board_scenario_with_its_headline_and_a_rule_on_every_row"),
         verbs=("headline",), differs=_GRAFANA),
    _row("2.9", "What needs a person now", ("area:overview", "area:inbox"), "mand health, Grafana health", _HEALTH_LINES,
         verbs=("health",), differs=_GRAFANA),
    _row("2.10", "Write numbers and health lines to the dashboards database; see it stopped", ("area:setup-check",), "mand dashboards",
         (f"{_T['settings']}::test_the_stack_reads_each_service_up_stopped_or_waiting_by_its_rule",), verbs=("dashboards",),
         differs="the writer stays a service of the stack; Setup check reads its last write and its beat, not its lines"),
    _row("2.11", "See what an agent hears about its issue and the rules for it", ("issue:page",), "mand brief, the brief tool",
         (f"{_T['issue']}::test_what_an_agent_hears_on_the_page_is_mand_brief_word_for_word",), verbs=("brief", "check", "mcp", "explain")),
    _row("2.12", "Check where agents run and what each zone holds, by name", ("area:runner",), "mand runner check",
         (f"{_T['runner']}::test_run_it_now_on_the_isolation_check_is_the_schedule_jobs_run_now_kept_as_the_person", *_RUNNER_FILES),
         verbs=("runner check",)),
    _row("2.13", "Do the steps that wait for you, each on a yes", ("area:inbox",), "mand runner steps",
         (f"{_T['inbox']}::test_each_reply_kind_on_the_inbox_is_kept_as_the_person_shown_at_once_and_refused_for_one_without_the_right",
          *_INBOX_WORDS), verbs=("runner steps",)),
    _row("2.14", "Start agents on waiting jobs; queue a job", ("area:runner",), "mand runner start, mand runner queue",
         (f"{_T['runner']}::test_the_queue_is_what_mand_runner_queue_keeps_and_start_and_queue_say_why_they_stay_in_a_terminal",
          f"{_T['runner']}::test_the_jobs_the_runner_took_are_what_mand_runner_start_said_of_each"), verbs=("runner start", "runner queue"),
         differs="both run on the runner's machine with its keys; Runner shows the queue and the jobs taken with their reasons, and starts nothing"),
    _row("2.15", "Install and check the wake hook that ends a run a person's word woke", ("area:setup-check",), "mand wake install, mand wake check",
         _READY_JSON, verbs=("wake", "wake install", "wake check")),
    _row("2.16", "Offer Mandately's tools to agents", ("area:setup-check",), "mand mcp", _READY_JSON),
    _row("2.17", "Check agents on the board against agents/*.md; push them", ("area:agents",), "mand agents check, mand agents push",
         _AGENTS_READ, verbs=("agents",), differs=_CHECK_GAP),
    _row("2.18", "Check skills against skills/; push them to the board and to the agents that name them", ("area:skills",),
         "mand skills check, mand skills push", _AGENTS_READ, verbs=("skills",), differs=_CHECK_GAP),
    _row("2.19", "List closed rows past retention; remove them", ("area:record",), "mand retention, --apply",
         (f"{_T['record']}::test_remove_now_and_scan_now_ask_the_schedules_job_once", f"{_T['record']}::test_record_tabs_in_each_inventory_scenario"),
         verbs=("retention", "retention --apply")),
    _row("2.20", "Write the signed export of the ledger for an auditor", ("area:record",), "mand export", _EXPORT, verbs=("export",)),
    _row("2.21", "Check a signed export against the published key", (), "mand verify", _EXPORT, verbs=("verify",),
         na="terminal-only: `mand verify` checks an export on the auditor's machine, where the stack is not; Record's Export tab names it, and the export test runs it on the download"),
    _row("2.22", "Find credentials in agents' transcripts and run output", ("area:record",), "mand leaks", _RECORD_KEPT, verbs=("leaks",)),
    _row("2.23", "See what a new version changes in ledger and rules; apply it", ("area:upgrade",), "mand upgrade, --apply",
         (f"{_T['settings']}::test_upgrade_reads_as_mand_upgrade_says_it_before_apply",
          f"{_T['settings']}::test_upgrade_shows_the_ledger_move_and_each_rewritten_file_with_its_diff_from_a_test_migration"),
         verbs=("upgrade", "upgrade --apply"), differs="`--apply` stays in the terminal: it migrates the ledger and rewrites the rules the page is served from"),
    _row("2.24", "Run the schedule's jobs on this machine, or list jobs and last runs", ("area:loops",), "mand schedule, --list",
         (f"{_T['loops']}::test_on_a_schedule_equals_mand_schedule_list_on_the_recorded_week",
          f"{_T['loops']}::test_run_it_now_is_kept_as_the_person_shown_at_once_refused_in_words_and_its_run_is_the_jobs_last"),
         verbs=("schedule", "schedule --list", "departure", "preflight", "defaults", "inbox", "notice", "replay", "admin")),
    _row("2.25", "Record one person's training (literacy) on a topic", ("area:record", "area:reports"), "mand training; mand report's training records",
         (f"{_T['record']}::test_add_a_record_writes_the_rows_mand_training_writes_as_the_person_and_shows_at_once",
          f"{_T['reports']}::test_each_training_record_reads_as_mand_report_prints_it_and_names_its_person_as_multica_does"), verbs=("training",)),
    _row("2.26", "Release work that needs a person's word", ("area:inbox", "issue:page", "area:starting", "area:overview"), "board word release",
         (*_INBOX_WORDS, *_ISSUE_WORDS, f"{_T['starting']}::test_the_holds_release_is_kept_as_the_person_shown_at_once_and_refused_for_one_without_the_right"),
         words=("release",)),
    _row("2.27", "Approve a held change or an ask (go)", ("area:inbox", "issue:page", "area:pull-requests"), "board word go",
         (*_INBOX_WORDS, *_ISSUE_WORDS, f"{_T['pulls']}::test_a_go_on_a_change_is_kept_as_the_person_shown_at_once_and_refused_for_one_who_may_not"),
         words=("go", "widen")),
    _row("2.28", "Hold: stop agents getting new work, then release", ("area:overview", "issue:page", "area:ships"), "board words hold, release",
         (f"{_T['overview']}::test_release_from_overviews_hold_row_is_kept_as_the_person_and_lifts_the_hold_on_the_next_pass", *_ISSUE_WORDS),
         words=("hold",)),
    _row("2.29", "Ship to users, naming issues or changes", ("area:ships", "area:inbox", "issue:page"), "board word ship",
         (f"{_T['ships']}::test_ship_all_on_what_waits_is_kept_as_the_holder_and_recorded_on_the_next_pass", *_INBOX_WORDS), words=("ship",)),
    _row("2.30", "After a failed deploy: rollback or rollforward", ("area:ships", "area:overview"), "board words rollback, rollforward",
         _SHIP_WORDS, words=("rollback", "rollforward", "repin")),
    _row("2.31", "Set a role's capacity", ("area:overview", "area:agents"), "control word capacity",
         (*_LEVERS, f"{_T['starting']}::test_starting_names_a_split_or_capacity_word_that_stands_as_the_source_and_who_said_it"),
         words=("capacity",)),
    _row("2.32", "Watch only / rules on", ("area:overview",), "control words watch, rules on; mand adopt and the word adopt",
         (*_LEVERS, f"{_T['overview']}::test_the_rules_line_says_what_the_header_says_when_the_boards_writes_are_off",
          f"{_T['overview']}::test_the_page_reads_the_preview_mand_adopt_prints_and_sends_and_records_nothing"),
         verbs=("adopt",), words=("watch", "rules on")),
    _row("2.33", "Start and end a shift", ("area:overview", "area:incidents"), "control words shift, shift end",
         (*_LEVERS, f"{_T['incidents']}::test_end_the_shift_is_kept_as_the_person_shown_at_once_and_refused_for_one_without_the_right"),
         words=("shift", "shift end")),
    _row("2.34", "Answer the quiet period's ask: initiative or debt", ("area:inbox",), "control words project, debt", _INBOX_WORDS, words=("project", "debt")),
    _row("2.35", "The team's own word for a command", ("area:company",), "lifecycle.yml words",
         (f"{_T['admin']}::test_go_to_offers_the_teams_own_words_from_lifecycle_yml", f"{_T['company']}::test_company_shows_every_section_with_where_each_value_comes_from"),
         differs="the words are read from lifecycle.yml `words` as the loader reads them (Go to offers them, Company says where each comes from); the board's own word prints nothing to compare"),
    _row("2.36", "Automatic go and automatic ship on or off by class", ("area:overview",), "control words autogo, autoship", _LEVERS,
         words=("autogo", "autoship")),
    _row("2.37", "Pause until a time; stop that cancels queued runs; resume", ("area:overview",), "control words pause, pause until, stop, resume",
         _LEVERS, words=("pause", "pause until", "stop", "resume")),
    _row("2.38", "Raise an appetite; release held past its run budget", ("area:inbox", "area:overview"),
         "board word appetite; control words autorelease, pot", (*_INBOX_WORDS, *_CONTROLS), words=("appetite", "autorelease", "pot")),
    _row("2.39", "Zoom an initiative or one phase", ("area:projects",), "the project's zoom (STK-3716)",
         (f"{_T['projects']}::test_projects_equals_each_projects_block_as_the_watch_read_it_on_the_made_week",),
         differs="the zoom is a setting of the project, read as the watch read the block; there is no board word for it"),
    *(_row(f"2.{40 + i}", f"Health finding {k}", ("area:overview",), "mand health line, Grafana health", _HEALTH_LINES, kinds=(k,), differs=_GRAFANA)
      for i, k in enumerate(("late", "failed_runs", "word_runs", "refused", "repeated_asks", "unposted_asks", "strays", "held_admissions",
                             "untriaged", "over_cap", "proposals", "watch", "isolation", "boxes", "control_hold", "control_capacity", "control_watch"))),
    _row("2.57", "Health finding kinds the code will add", ("area:overview",), "mand health line", _HEALTH_LINES,
         kinds=("control_shift", "dated_after", "unstarted", "unpushed_notices", "seats", "over_cap"),
         differs="every kind row 2.57 said the code would add is in core/health.py KINDS; the row of 11_ui_gaps.md is stale (the diff is proposed in the plan document)"),
    *(_row(f"2.{58 + i}", f"Report number: {label}", ("area:reports",), "mand report, Grafana flow and delivery", _REPORT_LINES, differs=_GRAFANA)
      for i, label in enumerate(("Merged changes", "Merged changes per week", "Share made by agents", "Issues done", "Issues done per week",
                                 "Release to done, median hours", "Filed to done, median hours", "Opened to merged, median hours",
                                 "Wait for a first review, median hours", "Person touches per merged change", "Owner touches per merged change",
                                 "Decisions per merged change", "Cost per merged change", "Oversight hours per merged change", "Deploys"))),
    *(_row(f"2.{73 + i}", f"Report section: {label}", ("area:reports",), "mand report, Grafana quality and rules", _REPORT_LINES, differs=_GRAFANA)
      for i, label in enumerate(("Merge-check verdicts by class", "Flow (per state, per period)", "DORA: deploy frequency, change fail rate, recovery",
                                 "Changes that came back", "Learning", "Scripts and agents", "Training records"))),
    _row("2.80", "Six Grafana dashboards: delivery, flow, headline, health, quality, rules", ("area:reports", "area:overview"), "Grafana in the stack",
         (f"{_T['reports']}::test_the_six_grafana_dashboards_each_name_their_part_of_the_app",), differs=_GRAFANA),
    _row("2.81", "Outcome-layer report lines", ("area:reports",), "mand headline's outcome lines", _REPORT_LINES),
    _row("2.82", "The ledger's hash chain: verify, erasure records", ("area:record",), "mand verify; evidence/chain.py", _RECORD_KEPT),
    _row("2.83", "Redaction: a rules file or a row holding a credential's shape is refused", ("area:record", "area:overview"), "the refusal in the terminal",
         (f"{_T['record']}::test_a_rules_change_that_holds_a_credentials_shape_is_refused_naming_its_kind",
          f"{_T['overview']}::test_the_bars_last_pass_says_each_of_its_states")),
    _row("2.84", "Key rotation: keys by name with a due day", ("area:record",), "mand ledger --kind rotation",
         (f"{_T['record']}::test_keys_read_as_mand_ledger_kind_rotation_says",)),
    _row("2.85", "Signed export in the AGT form", ("area:record",), "mand export", _EXPORT),
    _row("2.86", "Asks: what, options, default, deadline; open, unposted, repeated, answered, moot", ("area:inbox", "issue:page", "look:page"), "board issues and comments; mand look",
         (*_INBOX_WORDS, f"{_T['issue']}::test_every_ask_state_is_read_with_the_rule_that_puts_it_there",
          f"{_T['issue']}::test_an_asks_deadline_is_its_works_time_limit_where_its_state_has_one",
          f"{_T['look']}::test_the_look_page_reads_its_kit_as_mand_look_prints_it"), verbs=("look",)),
    _row("2.87", "Incidents: open from alerts, triage note, waiting, resolved, closed; severity", ("area:incidents",), "board issues; Grafana",
         (f"{_T['incidents']}::test_every_incident_an_alert_opened_is_listed_open_or_closed_as_the_ledger_keeps_it",
          f"{_T['incidents']}::test_sentrys_fatal_ranks_first_and_a_burst_by_its_most_severe_alert"), differs=_GRAFANA),
    _row("2.88", "Rule proposals: pull requests Mandately opens to change a rule", ("area:pull-requests", "area:inbox"), "health finding proposals; GitHub",
         (f"{_T['pulls']}::test_a_rule_proposal_names_its_pull_request_with_the_answers_behind_it_and_its_go_is_given_there",)),
    _row("2.89", "Release by delegation: the Reviewer's agree starts class D/E work", ("area:inbox", "area:starting"), "board comments; watch pass line",
         (*_INBOX_WORDS, f"{_T['starting']}::test_a_request_the_admission_skipped_waits_naming_its_row_with_the_wait_it_read")),
    _row("2.90", "Admission: who holds a slot, who waits, why held, wip, windows, split", ("area:starting", "area:overview"),
         "ledger data.admission; health held_admissions; control word split",
         (f"{_T['starting']}::test_a_request_the_admission_skipped_waits_naming_its_row_with_the_wait_it_read",
          f"{_T['starting']}::test_a_skip_of_the_admit_table_reads_by_its_facts_never_as_an_admission_rows_wait",
          f"{_T['starting']}::test_starting_names_a_split_or_capacity_word_that_stands_as_the_source_and_who_said_it",
          *_CONTROLS), words=("split",)),
    _row("2.91", "Test boxes: wanted, running, over until, deleted", ("area:runner",), "the Minter's pass; health boxes", _RUNNER_FILES),
    _row("2.92", "Merge and restack of pull requests; refusals with the reason", ("area:pull-requests",), "board and PR notes",
         (f"{_T['pulls']}::test_the_integrators_records_are_listed_newest_first_in_the_words_they_were_recorded_with",
          f"{_T['pulls']}::test_a_change_the_forge_would_not_merge_says_the_forges_reason_never_that_its_checks_run")),
    _row("2.93", "Ships: trains, planes, preflight, smoke, riding / stopped / failed / shipped", ("area:ships",), "board and PR notes; ledger ship rows", _TRAINS),
    _row("2.94", "Consent: read a request's Consent block, what it binds, what was missing at filing", ("issue:page",), "issue text; intake note", _ISSUE_ROWS, differs=_LEDGER_ROWS),
    _row("2.95", "Steps for a person: filed by an agent, run on a yes, closed", ("area:inbox",), "board; mand runner steps",
         (f"{_T['inbox']}::test_each_reply_kind_on_the_inbox_is_kept_as_the_person_shown_at_once_and_refused_for_one_without_the_right",),
         differs="a step's Copy, Done and Not now are kept as the person; `mand runner steps` runs the step on the person's own machine, which no page can, so the owner's look covers it"),
    _row("2.96", "Plans: a request split into items; who may plan", ("issue:page",), "board comment; board word draft",
         (*_ISSUE_ROWS, f"{_T['issue']}::test_the_drafts_confirmation_is_kept_as_the_person_and_refused_for_one_without_the_right"), words=("draft",), differs=_LEDGER_ROWS),
    _row("2.97", "Initiatives: a project's stage and outcome list read from its description", ("area:projects",), "board project text",
         (f"{_T['projects']}::test_projects_equals_each_projects_block_as_the_watch_read_it_on_the_made_week",)),
    _row("2.98", "Kind of work and playbook of each item; re-typed items", ("issue:page",), "board metadata kind, playbook; board word class",
         (*_ISSUE_ROWS, f"{_T['issue']}::test_the_class_of_work_is_a_pick_of_classes_yml_kept_as_the_person_and_refused_without_the_right"), words=("class",), differs=_LEDGER_ROWS),
    _row("2.99", "Spend: month to date, pace, cap, warned / past_cap / unknown; bills per key", ("area:spend",), "mand health over_cap; one ask per budget",
         (f"{_T['spend']}::test_spend_equals_the_days_reading_mand_health_and_each_bill_and_seat_on_the_ledger",)),
    _row("2.100", "Skills and agents versions: which version a run had", ("issue:page",), "ledger run rows", _ISSUE_ROWS, differs=_LEDGER_ROWS),
    _row("2.101", "The merge check's own post and who may post it", ("area:integrations", "area:pull-requests"), "GitHub commit status",
         (f"{_T['integrations']}::test_the_merge_check_card_says_who_posts_it_and_whom_main_requires_it_from",
          f"{_T['pulls']}::test_each_verdict_names_the_rule_that_decides_it_with_its_file"),
         differs="the card reads who posts the check and whom main requires it from as the setup check's protection piece read it; the commit status on GitHub itself is read on the owner's stack only"),
    _row("2.102", "The standards mapping per pack", ("area:record",), "legal/standards-mapping.md",
         (f"{_T['record']}::test_standards_reads_each_row_as_its_file_writes_it",)),
    _row("2.103", "The cutover of the operating team's board", (), "a host session's checklist", (),
         na="one-time: the cutover of 2026-11-11 to 11-15 was a host session, done; nothing reads it again"),
    _row("2.104", "Notices pushed to a team chat; what failed to push", ("area:integrations",), "ledger notice rows",
         (f"{_T['integrations']}::test_the_team_chats_card_reads_each_notice_the_watch_keeps_and_the_rules_that_decided_them",)),
    _row("2.105", "Seat limits: seat on a limit until its reset; lend an idle seat", ("area:runner", "area:roles"), "ledger seat rows", (*_RUNNER_FILES, *_AGENTS_READ)),
    _row("2.106", "Subscriptions: seat cost at list price beside billed", ("area:spend",), "ledger seat rows",
         (f"{_T['spend']}::test_spend_equals_the_days_reading_mand_health_and_each_bill_and_seat_on_the_ledger",)),
    _row("2.107", "Checked starts: a mention that started no run; a likely twin; the plan's environment", ("issue:page",), "ledger rows", _ISSUE_ROWS, differs=_LEDGER_ROWS),
    _row("2.108", "Host-session work: a person's take starts work and covers sub-issues", ("issue:page",), "board metadata host_session", _ISSUE_ROWS, differs=_LEDGER_ROWS),
    _row("2.109", "Dependencies: after lifted when its blockers close; a date in after", ("issue:page", "area:overview"), "board metadata after; health dated_after",
         (*_ISSUE_ROWS, *_HEALTH_LINES)),
    _row("2.110", "Close on landing: item to done, request closed after its last item", ("issue:page",), "core/closing.py on the watch's pass", _ISSUE_ROWS, differs=_LEDGER_ROWS),
    _row("2.111", "Landing for agents that cannot push: an approved commit becomes a pull request", ("issue:page",), "ledger land rows", _ISSUE_ROWS, differs=_LEDGER_ROWS),
    _row("2.112", "Review rounds: a cap that asks the owner; the Conductor's review as the one that counts", ("issue:page",), "ledger review rows", _ISSUE_ROWS, differs=_LEDGER_ROWS),
    _row("2.113", "Steward path: knowledge changes merged alone inside a scope; weekly canary result", ("area:pull-requests", "area:flows-pull-requests"),
         "ledger steward rows", (f"{_T['pulls']}::test_the_stewards_pass_and_its_changes_are_named_on_the_change_and_on_its_merge",
                                 f"{_T['flowrules']}::test_the_stewards_last_canary_reads_as_the_ledger_keeps_it")),
    _row("2.114", "Alert sources: Sentry and uptime probes become incidents", ("area:incidents", "area:integrations"), "connections.yml alerts; ledger incident rows",
         (f"{_T['incidents']}::test_every_incident_an_alert_opened_is_listed_open_or_closed_as_the_ledger_keeps_it",
          f"{_T['integrations']}::test_integrations_reads_each_board_scenario_with_the_rule_and_file_on_every_row")),
    _row("2.115", "A team's own jobs on the schedule", ("area:loops",), "mand schedule --list",
         (f"{_T['loops']}::test_a_teams_own_jobs_are_listed_with_their_last_runs_as_every_job_is",)),
    _row("2.116", "Routing: which agent takes which item, on which seat", ("area:roles", "area:runner"), "routing.yml; the run row's seat", (*_AGENTS_READ, *_RUNNER_FILES)),
    _row("2.117", "The shift's services: what is measured, budget, window, owner, alert", ("area:flows-incidents",), "shift.yml",
         (f"{_T['flowrules']}::test_each_service_reads_its_five_values_and_the_trigger_its_spent_budget_raises",
          f"{_T['flowrules']}::test_the_shift_and_sources_read_as_the_rules_give_them"),
         differs="the services are read from shift.yml as core.shift reads it; nothing else prints them"),
    _row("2.118", "Rules docs: docs/rules pages for each file, linked from every rule reference", ("area:files",), "RULES_DOCS in the Files tab",
         (f"{_T['kit']}::test_every_file_rules_docs_names_links_a_page_of_the_built_docs_and_the_session_gives_each",
          f"{_T['kit']}::test_a_rule_reference_links_its_files_docs_page_and_never_inside_a_link",
          f"{_T['admin']}::test_guard_5_12_a_schema_key_arrives_with_its_title_its_place_and_its_docs_line"),
         differs="a docs link is a link, not a reading: the kit's tests hold each RULES_DOCS name to a page of the built docs, and every rule reference to its file's page"),
    _row("5.7", "Every mand verb has a screen or is listed as terminal-only", (), "nothing checked it",
         (f"{_T['admin']}::test_guard_5_7_every_mand_verb_has_its_screen_or_is_terminal_only_with_why",), na="a test, not a screen (STK-4490)"),
    _row("5.8", "Every board word in COMMANDS and control.py has a control, or is listed as board-only", (), "nothing checked it",
         (f"{_T['admin']}::test_guard_5_8_every_board_word_has_its_control_or_is_board_only_with_why",), na="a test, not a screen (STK-4490)"),
)


def _tests_in(file: str) -> set[str]:
    """The test functions a test file defines, by name (`tests/<file>`)."""
    import ast
    tree = ast.parse((Path(__file__).resolve().parent / file).read_text())
    return {n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")}


def test_parity_every_row_of_outcome_3_names_its_screen_its_source_and_its_proof():
    """The table holds the 120 rows of outcome 3, each with a view the app declares or `na` with why, a source, and
    proof tests that exist; every verb of VERB_SCREENS and every word of WORD_CONTROLS is a row's, on a view of the
    screen the map names it to; every finding kind a row names is in core/health.py KINDS; the number rows are
    core/metrics.py MEASURES in order and the section rows hold cli/dashboards.py REPORTS; the health, verb and word
    rows are the ones the guards read. A row that goes stale fails here by its number."""
    from mandately.cli import dashboards, page as page_
    from mandately.core import health, metrics
    rows = {r["n"]: r for r in PARITY}
    assert len(PARITY) == len(rows) == 120
    assert set(rows) == {f"2.{i}" for i in range(1, 119)} | {"5.7", "5.8"}
    screens = {v: s for s in page_.found() for v in s.views}
    wrong = []
    for r in PARITY:
        if r["na"]:
            wrong += [f"{r['n']}: n/a with a view"] if r["views"] else []
        elif not r["views"] or not r["proof"]:
            wrong.append(f"{r['n']}: no view or no proof")
        wrong += [f"{r['n']}: {v} is no view of the app" for v in r["views"] if v not in screens]
        for proof in r["proof"]:
            file, name = proof.split("::")
            if name not in _tests_in(file):
                wrong.append(f"{r['n']}: {proof} is gone")
        for verb in r["verbs"]:
            place = admin.VERB_SCREENS.get(verb)
            if place is None:
                wrong.append(f"{r['n']}: {verb} is no verb of VERB_SCREENS")
            elif not place.startswith(admin.TERMINAL_ONLY) and place not in {screens[v].name for v in r["views"]}:
                wrong.append(f"{r['n']}: the map puts {verb} on {place}, which holds none of its views")
            elif place.startswith(admin.TERMINAL_ONLY) and not r["na"] and not r["differs"] and not r["views"]:
                wrong.append(f"{r['n']}: {verb} is terminal-only and the row says neither why nor where it reads")
        for word in r["words"]:
            place = admin.WORD_CONTROLS.get(word)
            if place is None:
                wrong.append(f"{r['n']}: {word} is no word of WORD_CONTROLS")
            elif not place.startswith(admin.BOARD_ONLY) and place not in {screens[v].name for v in r["views"]}:
                wrong.append(f"{r['n']}: the map puts {word} on {place}, which holds none of its views")
        wrong += [f"{r['n']}: {k} is no kind of core/health.py KINDS" for k in r["kinds"] if k not in health.KINDS]
    covered = {v for r in PARITY for v in r["verbs"]}
    board_only = {w for w, p in admin.WORD_CONTROLS.items() if p.startswith(admin.BOARD_ONLY)}
    wrong += [f"the table lacks the verb {v}" for v in admin.VERB_SCREENS if v not in covered]
    wrong += [f"the table lacks the word {w}" for w in admin.WORD_CONTROLS if w not in {w for r in PARITY for w in r["words"]} | board_only]
    assert wrong == [], "\n".join(wrong)
    assert [rows[f"2.{58 + i}"]["title"] for i in range(15)] == [f"Report number: {label}" for _, label in metrics.MEASURES]
    sections = " ".join(rows[f"2.{73 + i}"]["title"] for i in range(7))
    assert all(label in sections for _, label in dashboards.REPORTS), dashboards.REPORTS
    named = {k for r in PARITY for k in r["kinds"]}
    assert {"late", "watch", "control_shift", "dated_after", "unstarted", "unpushed_notices", "seats"} <= named <= set(health.KINDS)
    assert rows["5.7"]["proof"][0].endswith("test_guard_5_7_every_mand_verb_has_its_screen_or_is_terminal_only_with_why")
    assert admin.VERB_SCREENS["init"].startswith(admin.TERMINAL_ONLY) and rows["2.1"]["na"].startswith("terminal-only")
    assert admin.VERB_SCREENS["verify"].startswith(admin.TERMINAL_ONLY) and rows["2.21"]["na"].startswith("terminal-only")


def test_parity_every_row_names_where_it_differs_or_a_proof_that_holds_the_source_equal():
    """Each row with a screen either names the difference that stands between the screen and what it had, or its
    proofs include a test whose name or docstring says it holds the screen equal to the source (equals, same, as
    `mand`, word for word, as the ledger keeps it): a row with neither is a claim with no check."""
    import ast
    said = {}
    for file in {p.split("::")[0] for r in PARITY for p in r["proof"]}:
        tree = ast.parse((Path(__file__).resolve().parent / file).read_text())
        for n in tree.body:
            if isinstance(n, ast.FunctionDef) and n.name.startswith("test_"):
                said[f"{file}::{n.name}"] = (n.name.replace("_", " ") + " " + (ast.get_docstring(n) or "")).lower()
    holds = re.compile(r"equal|same|mand |word for word|as the ledger keeps|as .* (says|prints|writes|reads|gives)|parity|records the transition")
    unchecked = [r["n"] for r in PARITY if r["views"] and not r["differs"]
                 and not any(holds.search(said.get(p, "")) for p in r["proof"])]
    assert unchecked == [], unchecked


# The lever words of rows 2.31, 2.33, 2.36 and 2.37, each said on the control issue through the page as the owner, the
# watch's pass recording it, and the lever read back on Overview's Controls (cli/overview.py `levers`): (the word, the
# control's key, what its value then says). In order: each lever set, then each put back.
LEVER_TRIP = (("capacity Builder 2", "capacity:builder.md", r"^Set by ann@wexby\.test on \d+ \w+; its role file says \d+$"),
              ("shift", "shift", r" first, by ann@wexby\.test on \d+ \w+$"),
              ("autogo D", "autogo", r"^Class D as classes\.yml says, by ann@wexby\.test on \d+ \w+$"),
              ("autoship D+C", "autoship", r"^Classes D and C as classes\.yml says, by ann@wexby\.test on \d+ \w+$"),
              ("pause until 18:00", "work", r"^Paused until 18:00[^,]*, by ann@wexby\.test on \d+ \w+$"),
              ("stop", "work", r"^Stopped, by ann@wexby\.test on \d+ \w+$"),
              ("resume", "work", r"^On$"),
              ("shift end", "shift", r"^None$"),
              ("capacity Builder", "capacity:builder.md", r"^As its role file says$"),
              ("autogo", "autogo", r"^As classes\.yml says$"),
              ("autoship", "autoship", r"^As classes\.yml says$"))


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_parity_each_lever_word_said_on_the_control_issue_reads_back_on_overviews_controls(scenario):
    """Rows 2.31, 2.33, 2.36 and 2.37: each lever word, said on the control issue through the page (`/api/word`, as a
    comment there says it) and recorded by the watch's pass as the word's own `control.<lever>` transition, reads back
    on Overview's Controls as the value that word set and who said it; said again alone, each goes back to its file."""
    from mandately.core import control
    h = sign_in(scenario, "tok-ann")[0]
    for text, key, value in LEVER_TRIP:
        _word(scenario, h, text)
        status, _, d = current(scenario, "/api/overview", headers=h)
        assert status == 200, d
        row = next(r for r in d["levers"]["rows"] if r["key"] == key)
        assert re.search(value, row["value"]), (text, row["value"])
        assert row["rule"]["file"] == "core/control.py" and row["rule"]["key"].startswith("control."), (text, row["rule"])
    led = SQLiteLedger(scenario.ledger)
    try:
        said = [(t.rule, t.actor) for t in led.transitions(f"board:{HISTORY_CONTROL}") if t.rule.startswith("control.")]
        lv = control.levers(HISTORY_CONTROL, led)
    finally:
        led.db.close()
    assert len(said) >= len(LEVER_TRIP) and {a for _, a in said} == {"ann@wexby.test"}, said
    assert (lv.mode, lv.shift, lv.autogo, lv.autoship, lv.capacity) == ("run", None, None, None, {}), "every lever back"


# The frames of the parity check (STK-4505): each screen whose source is a command the ledger alone answers, beside
# that command's text on the Watch week's data (`<view>-parity-watch-week-1280-light.png`, and the text beside it as
# `.txt`), under the test's tmp_path and MAND_SHOTS_DIR, so a person can see the two side by side. `mand ready`,
# `mand runner check` and `mand agents check` read the machine and the board, so their text is not drawn here: the
# owner's look on the operating team's own stack covers them (the plan document's step).
PARITY_FRAMED = {"area:overview": ("mand health",), "area:reports": ("mand report", "mand headline"),
                 "area:loops": ("mand schedule --list",), "area:setup-check": ("mand ledger",), "issue:page": ("mand brief WX-3",)}


def _terminal_text(srv, command: str, capsys, monkeypatch) -> str:
    """What `command` prints on the scenario's rules, ledger and state, at the page's clock, as each verb builds its
    text (cli/dashboards, cli/report, core/brief) or as `mand` runs it in this process (schedule, ledger)."""
    from mandately.cli import dashboards, local, overview, report, page as page_
    from mandately.cli import schedule as schedule_cli
    from mandately.core import brief as core_brief
    pol, now, root, state = policy.load(srv.rules), srv.keeper.clock(), str(srv.rules.parent), str(srv.ledger.parent)
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    if command in ("mand schedule --list", "mand ledger"):
        monkeypatch.setattr(schedule_cli, "_now", lambda: now)
        monkeypatch.setattr(local, "here", lambda: srv.ledger.parent)
        capsys.readouterr()
        assert cli.main(["-C", root, *command.split()[1:], "--state", state]) == 0
        return capsys.readouterr().out
    led = SQLiteLedger(srv.ledger)
    try:
        if command == "mand health":
            data = dashboards.health_data(pol, led, now, overview.HOURS, core_schedule.jobs_watched(srv.rules),
                                          page_.register(srv.rules))
            return dashboards.health_text(data, srv.ledger)
        if command.startswith("mand brief "):
            key = command.split()[-1]
            return core_brief.brief_text(key, None, led.get(f"board:{key}"), pol, led)
        week = current(srv, "/api/reports", headers=sign_in(srv, "tok-ann")[0])[2]["week"]
        since, until = (datetime.datetime.fromisoformat(week[k]) for k in ("since", "until"))
        base = dashboards._baseline(srv.ledger.parent)
        if command == "mand report":
            return report.report_text(report.report_data(pol, led, since, until, base, True, until), "This week", srv.ledger)
        assert command == "mand headline", command
        return dashboards.headline_text(dashboards.headline_data(pol, led, since, until, base, until), "This week", srv.ledger)
    finally:
        led.db.close()


def _beside(twin, shot: bytes, texts: list[tuple[str, str]], width: int, path: Path) -> None:
    """One frame: the screen's shot on the left, each command's text on the right, saved at `path`."""
    import base64
    import html
    right = "".join(f"<h2>{html.escape(c)}</h2><pre>{html.escape(t)}</pre>" for c, t in texts)
    twin.set_content(f"<html><body style='margin:0;background:#fff;color:#000;font:13px/1.4 monospace'>"
                     f"<div style='display:flex;align-items:flex-start'><img style='width:{width}px;flex:none' "
                     f"src='data:image/png;base64,{base64.b64encode(shot).decode()}'>"
                     f"<div style='padding:16px;width:720px'><style>pre{{white-space:pre-wrap}}</style>{right}</div></div></body></html>")
    twin.screenshot(path=str(path), full_page=True)


@pytest.mark.parametrize("scenario", ["Watch week"], indirect=True)
def test_parity_frames_each_screen_beside_its_commands_text_on_the_watch_week(scenario, browser, tmp_path, capsys, monkeypatch):
    """Each view of PARITY_FRAMED on the Watch week at 1280 px, light, framed beside what its commands print on the
    same ledger, rules and clock: the frame and its text under the test's tmp_path (and MAND_SHOTS_DIR), the text
    non-empty and naming the ledger the page reads, the screen clean (`_Frames.check`)."""
    width, into = 1280, _shots(tmp_path)
    frames = _Frames(scenario, browser, width, "light", into)
    twin = browser.new_page(viewport={"width": width + 760, "height": 900})
    wrong: dict[str, list[str]] = {}
    try:
        for view, commands in PARITY_FRAMED.items():
            frames.show(view)
            found = [f for f in frames.check(view) if (view, f) not in FOUND]
            if found:
                wrong[view] = found
            shot = frames.page.screenshot(full_page=True)
            texts = [(c, _terminal_text(scenario, c, capsys, monkeypatch)) for c in commands]
            for c, text in texts:
                assert text.strip(), c
                if c not in ("mand schedule --list", "mand brief WX-3"):
                    assert str(scenario.ledger) in text, (c, text[-300:])
            name = f"{_slug(view)}-parity-{_slug(scenario.name)}-{width}-light"
            for folder in into:
                (folder / f"{name}.txt").write_text("".join(f"$ {c}\n{t}\n" for c, t in texts))
                _beside(twin, shot, texts, width, folder / f"{name}.png")
                assert (folder / f"{name}.png").stat().st_size > 0
    finally:
        frames.page.close()
        twin.close()
    assert wrong == {}, wrong
