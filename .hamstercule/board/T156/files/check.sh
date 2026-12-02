# run from the worktree root: ham compute run -- sh .hamstercule/board/T156/files/check.sh
F=.hamstercule/board/T156/files
T=tests.test_agents.SeveralProjects.test_nodes_sharing_one_slot_never_ask_for_a_task_they_have_no_slot_for
echo "=== test_agents + test_node_update, with the change ==="
python3 tests/run.py -j 8 test_agents test_node_update 2>&1 | tail -15
echo "=== the new test, 10 times ==="
for i in 1 2 3 4 5 6 7 8 9 10; do python3 -m unittest $T 2>&1 | tail -1; done
echo "=== the new test against the old node.py (should fail) ==="
cp hamstercule/node.py /tmp/node_new.$$.py
cp $F/in/node_old.py hamstercule/node.py
python3 -m unittest $T 2>&1 | tail -8
cp /tmp/node_new.$$.py hamstercule/node.py
