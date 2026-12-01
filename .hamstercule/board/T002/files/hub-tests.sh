#!/bin/sh
# The five tests T002 names, on this machine, with no global git identity.
hostname; nproc; echo "git email: $(git config --global user.email || echo none)"
GIT_CONFIG_GLOBAL=/dev/null python3 tests/run.py -j 5 test_team.Shared.test_one_owner_cannot_corner_the_tasks test_team.Shared.test_a_round_and_the_board_share_one_table_and_one_way_of_working test_provenance.Provenance.test_shared_words_reach_agents_fenced_with_who_wrote_them_and_their_trust test_fix_e.Board.test_a_title_that_says_it_reverts_a_commit_reverts_nothing test_board.Board.test_a_change_that_fails_the_check_goes_back_and_never_lands 2>&1 | tail -20
