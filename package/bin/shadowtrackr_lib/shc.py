"""Search head cluster coordination for the modular inputs.

On a search head cluster every member has the same input configuration (the
deployer pushes it, or conf replication copies it), and Splunk has no built-in
single-runner election for modular inputs: an enabled input runs on every
member, so one configured poll becomes N concurrent polls racing each other's
checkpoint. The inputs.conf.spec `run_only_one` setting is documented as
"currently not supported".

So the inputs coordinate themselves, the way Enterprise Security's own inputs
do: every member runs the script, and only the cluster captain does the work.
The checkpoints, the inventory and the event type catalogue live in the KV
store, which the cluster replicates, so when the captain role moves the new
captain continues where the old one stopped.

A standalone search head has no cluster roles and always runs.
"""

from typing import Iterable, Tuple

CAPTAIN_ROLE = "shc_captain"
MEMBER_ROLES = frozenset(("shc_member", CAPTAIN_ROLE))


def should_run(server_roles: Iterable[str]) -> Tuple[bool, str]:
    """Whether a node with these server roles (from /services/server/info)
    should run the scheduled inputs, and why."""
    roles = frozenset(server_roles or ())
    if not roles & MEMBER_ROLES:
        return True, "Not a search head cluster member: running the input here."
    if CAPTAIN_ROLE in roles:
        return True, "Search head cluster captain: running the input here."
    return False, (
        "Search head cluster member, but not the captain: nothing to do. The captain runs the scheduled "
        "inputs; the checkpoints and the inventory are in the replicated KV Store, so a new captain "
        "continues where the previous one stopped."
    )
