from dnslib import A, QTYPE, RR
from dnslib.server import BaseResolver, DNSServer

from app.session.manager import session_manager
from logging_ import metrics_logger
from settings import load_config


class SplitResolver(BaseResolver):
    def __init__(self, portal_ip, upstream):
        self.portal_ip = portal_ip
        self.upstream = upstream

    def resolve(self, request, handler):
        client_ip = handler.client_address[0]
        reply = request.reply()
        qname = request.q.qname
        qtype = QTYPE[request.q.qtype]

        authenticated = session_manager.get_active_session(client_ip) is not None

        if authenticated:
            try:
                upstream_reply = request.send(self.upstream, 53, timeout=3)
                from dnslib import DNSRecord

                return DNSRecord.parse(upstream_reply)
            except Exception:
                return reply

        if qtype == "A":
            reply.add_answer(RR(qname, QTYPE.A, rdata=A(self.portal_ip), ttl=10))
        return reply


class DNSInterceptor:
    def __init__(self):
        cfg = load_config()
        self.bind_ip = cfg["dns"]["bind_ip"]
        self.bind_port = cfg["dns"]["bind_port"]
        self.upstream = cfg["dns"]["upstream"]
        self.portal_ip = cfg["network"]["portal_ip"]
        self._server = None

    def start(self):
        resolver = SplitResolver(self.portal_ip, self.upstream)
        self._server = DNSServer(resolver, address=self.bind_ip, port=self.bind_port)
        self._server.start_thread()
        metrics_logger.log_system(f"DNS interceptor listening on {self.bind_ip}:{self.bind_port}")

    def stop(self):
        if self._server:
            self._server.stop()
            metrics_logger.log_system("DNS interceptor stopped")


dns_interceptor = DNSInterceptor()
