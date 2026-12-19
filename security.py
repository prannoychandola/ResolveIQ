"""Bounded request handling for loopback or single-instance portfolio hosting."""
import os,time
from collections import OrderedDict
from threading import Lock, BoundedSemaphore
from starlette.responses import JSONResponse
from fastapi import HTTPException

def public_demo():return os.getenv('RESOLVEIQ_PUBLIC_DEMO','0')=='1'
def body_limit():return 768*1024 if public_demo() else 25*1024*1024
class Guard:
    def __init__(self,app):
        self.app=app;self.lock=Lock();self.clients=OrderedDict();self.global_start=0.;self.global_count=0
    def allow(self,ip):
        now=time.monotonic()
        with self.lock:
            if now-self.global_start>=60:self.global_start=now;self.global_count=0
            if self.global_count>=180:return False
            start,count=self.clients.pop(ip,(now,0))
            if now-start>=60:start,count=now,0
            self.clients[ip]=(start,count)
            if len(self.clients)>4096:self.clients.popitem(last=False)
            if count>=90:return False
            self.clients[ip]=(start,count+1);self.global_count+=1;return True
    async def __call__(self,scope,receive,send):
        if scope['type']!='http':return await self.app(scope,receive,send)
        path=scope.get('path','');method=scope.get('method','')
        async def secured_send(message):
            if message['type']=='http.response.start':
                headers=message.setdefault('headers',[])
                headers.extend([(b'x-content-type-options',b'nosniff'),(b'x-frame-options',b'DENY'),
                    (b'referrer-policy',b'no-referrer'),(b'permissions-policy',b'camera=(), microphone=(), geolocation=()')])
                if path not in ('/docs','/redoc'):
                    headers.append((b'content-security-policy',b"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"))
                if not path.startswith('/static/'):headers.append((b'cache-control',b'no-store'))
            await send(message)
        async def reject(code,detail):await JSONResponse({'detail':detail},status_code=code)(scope,receive,secured_send)
        if public_demo() and method in ('POST','PATCH','DELETE') and not self.allow((scope.get('client') or ('unknown',0))[0]):
            return await reject(429,'Demo rate limit exceeded. Retry in a minute.')
        if method in ('POST','PUT','PATCH'):
            limit=body_limit();headers=dict(scope.get('headers',[]))
            if b'content-length' in headers:
                try:length=int(headers[b'content-length'])
                except ValueError:return await reject(400,'Invalid content length')
                if length<0:return await reject(400,'Invalid content length')
                if length>limit:return await reject(413,'Request exceeds body limit')
            parts=[];total=0
            while True:
                msg=await receive()
                if msg['type']=='http.disconnect':return
                if msg['type']!='http.request':continue
                chunk=msg.get('body',b'');total+=len(chunk)
                if total>limit:return await reject(413,'Request exceeds body limit')
                parts.append(chunk)
                if not msg.get('more_body'):break
            data=b''.join(parts);delivered=False
            async def replay():
                nonlocal delivered
                if not delivered:delivered=True;return {'type':'http.request','body':data,'more_body':False}
                return await receive()
            return await self.app(scope,replay,secured_send)
        await self.app(scope,receive,secured_send)
gate=BoundedSemaphore(2)
def bounded(f,*args):
    if not gate.acquire(blocking=False):raise HTTPException(429,'Analysis capacity reached; retry shortly')
    try:return f(*args)
    finally:gate.release()
