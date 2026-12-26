# Copyright 2026 EtalonWorks LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""A command asked to stop still tidies up after itself."""

import contextlib
import signal
import threading


def _stop(number, _frame):
    for each in (signal.SIGINT, signal.SIGTERM, getattr(signal, "SIGHUP", None)):
        if each is not None:
            signal.signal(each, signal.SIG_IGN)  # a second press must not break into the clean-up
    raise SystemExit(128 + number)  # unwinds, so that temporary and part files are removed


@contextlib.contextmanager
def tidily():
    """Within this, SIGTERM, Ctrl-C (SIGINT) and a closed terminal (SIGHUP) unwind the program. After the first, others are ignored while it unwinds.
    Ctrl-C and a closed terminal stay ignored where they were (a background job, nohup). Only the main thread may say
    so; elsewhere nothing changes."""
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    numbers = [signal.SIGTERM]
    for number in (signal.SIGINT, getattr(signal, "SIGHUP", None)):  # Windows has no SIGHUP
        if number is not None and signal.getsignal(number) != signal.SIG_IGN:
            numbers.append(number)
    before = {number: signal.signal(number, _stop) for number in numbers}
    try:
        yield
    finally:
        for number, handler in before.items():
            signal.signal(number, signal.SIG_DFL if handler is None else handler)


def leave_to_the_parent():
    """For a worker process: Ctrl-C reaches it too, and the parent is the one to act on it."""
    signal.signal(signal.SIGINT, signal.SIG_IGN)
