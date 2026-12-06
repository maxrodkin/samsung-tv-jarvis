"""Single-use call lifecycle, independent of HTTP transport."""
from threading import Lock, Timer
import time


class Once:
    def __init__(self, create, hangup, end_bridge, seconds=50):
        self.create,self.hangup,self.end_bridge=create,hangup,end_bridge
        self.seconds=seconds
        self.lock=Lock()
        self.phase='ready'
        self.session=self.call_id=self.timer=None
        self.deadline=0

    def begin(self, begin_bridge):
        with self.lock:
            if self.phase!='ready':raise PermissionError
            self.phase='spent'
            self.session=begin_bridge()
            self.deadline=time.monotonic()+self.seconds
            self.phase='armed'
            self.timer=Timer(self.seconds,self.stop)
            self.timer.daemon=True
            self.timer.start()
            return self.session

    def valid(self,session):
        return session==self.session and self.phase in ('armed','creating','active') and time.monotonic()<self.deadline

    def offer(self,session,sdp):
        with self.lock:
            if not self.valid(session) or self.phase!='armed':raise PermissionError
            self.phase='creating'
        try:
            call_id,answer=self.create(sdp)
        except Exception:
            self.stop()
            raise
        with self.lock:
            if self.valid(session):
                self.phase='active'
                self.call_id=call_id
                return answer
        self.hangup(call_id)
        raise PermissionError

    def stop(self):
        with self.lock:
            if self.phase in ('ready','spent'):return
            self.phase='spent'
            self.timer.cancel()
            call,session=self.call_id,self.session
        try:
            if call:self.hangup(call)
        finally:self.end_bridge(session)
