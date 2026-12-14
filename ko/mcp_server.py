import os
from mcp.server.fastmcp import FastMCP
from . import core
svc=FastMCP('KnowledgeOps Local')
role=os.environ.get('KNOWLEDGE_MCP_ROLE','guest')
if role not in ('guest','staff','operator'):raise ValueError('MCP role is guest, staff or operator')

@svc.tool()
def search_knowledge(question:str)->dict:
    a=core.answer(question,role)
    return {k:a[k] for k in ('answer','citations','retrieval_status','human_review_required')}

@svc.tool()
def get_order_status(order_id:str)->dict:
    pool={'NL-1001':'paid','NL-1002':'issued'} if role=='guest' else {'NL-1001':'paid','NL-1002':'issued','NL-1003':'in_review'}
    if order_id not in pool:return {'status':'not_found'}
    return {'status':pool[order_id],'id':order_id}

@svc.tool()
def list_open_tickets()->list[dict]:
    if role!='operator':raise PermissionError
    with core.db() as conn:return [dict(t) for t in conn.execute("SELECT id,subject,priority FROM tickets WHERE status='open' ORDER BY id LIMIT 10")]

@svc.tool()
def propose_ticket_update(ticket_id:int,feedback:str)->dict:
    return core.draft_ticket(ticket_id,role,feedback)

if __name__=='__main__':
    core.seed();svc.run(transport='stdio')
