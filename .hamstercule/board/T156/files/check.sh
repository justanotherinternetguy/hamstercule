set -x
python3 tests/run.py -j 8 test_agents.SeveralProjects test_node_update 2>&1 | tail -15
for i in 1 2 3 4 5; do python3 -m unittest tests.test_agents.SeveralProjects.test_nodes_sharing_one_slot_never_ask_for_a_task_they_have_no_slot_for 2>&1 | tail -1; done
echo "=== against the old node.py (should fail) ==="
cp hamstercule/node.py /tmp/node_new.py
git show HEAD:hamstercule/node.py > hamstercule/node.py
python3 -m unittest tests.test_agents.SeveralProjects.test_nodes_sharing_one_slot_never_ask_for_a_task_they_have_no_slot_for 2>&1 | tail -6
cp /tmp/node_new.py hamstercule/node.py
