"""Video acquisition test: four two-second Bpod trials while every camera group records.

The cameras are the run's camera session (the setup's camera groups through their
backends), as in every task that records video; under ``--simulate`` the session is a
stand-in that starts nothing.
"""

import logging
import time
from multiprocessing import Queue

from murineshiftwork.hardware.camera.session import CameraSession
from murineshiftwork.logic.task_process import TaskProcess, TaskRunner
from pybpodapi.protocol import Bpod
from pybpodapi.state_machine import StateMachine

try:
    from murineshiftwork.logic.errors import RunRefusedError
except ImportError:  # an msw-core without it: the refusal is a plain ValueError
    RunRefusedError = ValueError  # type: ignore[misc,assignment]


class Task(TaskRunner):
    def run(self):
        trial_index = 0
        max_trials = 4
        while self.continue_task and trial_index < max_trials:
            logging.info(f"Trial {trial_index}")

            sma = StateMachine(bpod=self.bpod)
            sma.add_state(
                state_name="test_state_1",
                state_timer=1,
                state_change_conditions={Bpod.Events.Tup: "test_state_2"},
                output_actions=[],
            )
            sma.add_state(
                state_name="test_state_2",
                state_timer=1,
                state_change_conditions={Bpod.Events.Tup: "exit"},
                output_actions=[],
            )
            self.bpod.send_state_machine(sma)

            if not self.bpod.run_state_machine(sma):
                logging.warning("No data returned.")
                break

            trial_index += 1

        self.input_kwargs["objects"]["kill_queue"].put(True)
        logging.debug("Exiting Task.")


def run_task(**args_dict):
    """Task: test video."""
    args_dict.update({"objects": {"kill_queue": Queue()}, "auto_start": False})

    cameras = CameraSession.from_run(args_dict, record_video=True)
    if not cameras:
        raise RunRefusedError(
            "_test_video records video, but the setup has no camera group: "
            "add one to the setup's cameras"
        )
    cameras.open()

    try:
        with TaskProcess(**args_dict) as tp:
            cameras.start(tp.session_paths)
            time.sleep(5)

            tp.run_task()
            while tp.is_running():
                try:
                    time.sleep(1)
                except KeyboardInterrupt:
                    tp.stop_task()

            cameras.stop("completed")
            time.sleep(1)
    finally:
        cameras.stop("aborted")  # no-op once stopped


if __name__ == "__main__":
    print("main")
