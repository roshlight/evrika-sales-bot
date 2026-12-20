"""Schemas omit chat_id: a model cannot choose another contact."""
def tool(name, properties, required=()):
    return {'type':'function','function':{'name':name,'description':name.replace('_',' '),'parameters':{'type':'object','properties':properties,'required':list(required),'additionalProperties':False}}}

S={'type':'string'}

class HandoffNotSentError(Exception):
    """A definite pre-send failure; retry cannot duplicate a notification."""


def validate_handoff(args):
    for key, limit in (('reason', 300), ('summary', 2500)):
        value = args.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > limit:
            raise ValueError('Invalid handoff ' + key)

# Customer state is injected into the prompt already; a context tool only adds a round trip.
UPDATE_TOOL = tool('update_customer_context',{'customer_type':S,'country':S,'timezone':S,'academic_year':S,'lead_temperature':{'type':'string','enum':['cold','warm','hot','support']},'lead_score':{'type':'integer','minimum':0,'maximum':10},'lead_urgency':{'type':'string','enum':['low','normal','high']},'lead_notes':S,'stage':{'type':'string','enum':['entry','qualification','needs','recommendation','objection','decision','handoff','service','closed_won','closed_lost']},'request_kind':{'type':'string','enum':['sales','support','information','complaint','mixed']},'readiness':{'type':'string','enum':['unknown','exploring','comparing','selected','ready_to_buy','declined']},'last_customer_intent':S,'next_step':S,'open_questions':{'type':'array','items':S},'qualification_updates':{'type':'object','additionalProperties':{'type':'string'}},'children_updates':{'type':'array','items':{'type':'object','properties':{k:({'type':['integer','null']} if 'grade' in k else {'type':['boolean','null']} if k=='attends_local_school' else S) for k in ['label','current_grade','target_grade','completed_grade','attends_local_school','notes','academic_year']}}},'service_requests_updates':{'type':'array','items':{'type':'object','properties':{'id':{'type':'integer'},'child_label':S,'service_type':S,'status':{'type':'string','enum':['active','deferred','cancelled','completed']},'academic_year':S,'details':S}}}})

# objections needs a proper schema; patch after construction
UPDATE_TOOL['function']['parameters']['properties']['objections'] = {
    'type':'array',
    'items':{'type':'object','properties':{'text':S,'status':{'type':'string','enum':['open','answered','returned']}},'required':['text'],'additionalProperties':False},
}
UPDATE_TOOL['function']['description'] = ('Stage confirmed facts and sales-funnel state: known grade/country/year/goal, stage, request_kind, '
    'readiness, objections, next_step. Update only with facts the customer actually confirmed this turn; never save model guesses.')

HANDOFF_TOOL = tool('request_human_handoff',{'reason':{'type':'string','minLength':1,'maxLength':300},'summary':{'type':'string','minLength':1,'maxLength':2500},'client_consent':{'type':'boolean'}},['reason','summary','client_consent'])
HANDOFF_TOOL['function']['description'] = ('Request transfer to the configured manager only with contextual client consent. '
    'Readiness to buy is explicit consent to transfer for the purchase/registration step. Do not ask the customer to repeat consent when they say they are ready to enroll or want to proceed. '
    'A direct request for a human is also consent. For other situations, ask one natural permission question if needed. '
    'Summary must concisely label situation/stage, needs per child, agreed option/tariff and verified public terms '
    '(currency, period, from qualifier, year uncertainty), unresolved questions and next action. '
    'Mark unknown facts unknown. No transcripts, passwords, codes, card data or sensitive documents. '
    'Transport adds the actual customer contact; do not invent contacts. Recipient is fixed by configuration. '
    'Staging is not notification; never claim transfer before confirmed sending.')

CATALOG_TOOL = tool('search_school_knowledge',{'query':S},['query'])
CATALOG_TOOL['function']['description'] = ('Search the stable EdPalm reference corpus for factual educational information. '
    'This tool does not verify live prices, current availability, payments or individual eligibility.')
COMMERCIAL_TOOL = tool('search_commercial_offers', {'grade':{'type':'integer'},'market':S,'currency':S,'academic_year':S,'tariff':S,'contract_type':S})
COMMERCIAL_TOOL['function']['description'] = ('Find current verified, exactly applicable offers in the dynamic commercial catalog. '
    'An empty result means no offer is currently verified for the supplied scope; never infer or quote observations.')

# One structured model response per ordinary turn. Retrieval and commercial
# lookup are prepared by the application before generation; model-authored state
# remains a proposal validated and committed by Python.
TURN_SUBMISSION_TOOL = tool('submit_turn', {
    'reply': {
        'type':'string','minLength':1,'maxLength':6000,
    },
    'state_patch': {
        'type':'object',
        'properties': {
            'customer_type': {'type':'string','enum':['new','renewal','unknown']},
            'country': S, 'academic_year': S,
            'stage': {'type':'string','enum':['entry','qualification','needs','recommendation','objection','decision','handoff','service','closed_won','closed_lost']},
            'request_kind': {'type':'string','enum':['sales','support','information','complaint','mixed']},
            'readiness': {'type':'string','enum':['unknown','exploring','comparing','selected','ready_to_buy','declined']},
            'last_customer_intent': {'type':['string','null'],'maxLength':500},
            'active_child_label': {'type':['string','null'],'maxLength':120},
            'open_questions': {'type':'array','items':S,'maxItems':20},
            'resolved_open_questions': {'type':'array','items':S,'maxItems':20},
            'objections': {
                'type':'array',
                'items':{
                    'type':'object',
                    'properties':{
                        'id':S,'text':S,
                        'status':{'type':'string','enum':['open','answered','returned']},
                        'child_label':S,
                    },
                    'required':['text','status'],
                    'additionalProperties':False,
                },
                'maxItems':20,
            },
            'qualification_updates': {'type':'object','additionalProperties':{'type':'string'}},
            'children_updates': {
                'type':'array',
                'items':{
                    'type':'object',
                    'properties':{
                        'id':{'type':['integer','null']},
                        'label':S,
                        'current_grade':{'type':['integer','null']},
                        'target_grade':{'type':['integer','null']},
                        'completed_grade':{'type':['integer','null']},
                        'attends_local_school':{'type':['boolean','null']},
                        'notes':S,'academic_year':S,'need':S,
                        'primary_tariff':S,'alternative_tariff':S,
                    },
                    'required':['label'],
                    'additionalProperties':False,
                },
                'maxItems':10,
            },
            'service_requests_updates': {
                'type':'array',
                'items':{
                    'type':'object',
                    'properties':{
                        'id':{'type':'integer'},'child_label':S,'service_type':S,
                        'status':{'type':'string','enum':['active','deferred','cancelled','completed']},
                        'academic_year':S,'details':S,
                    },
                    'required':['service_type'],
                    'additionalProperties':False,
                },
                'maxItems':10,
            },
        },
        'additionalProperties':False,
    },
    'recommendation': {
        'type':'object','properties':{
            'child_label': S,'primary_tariff': S,'alternative_tariff': S,
            'reason': {'type':'string','maxLength':500},'need': {'type':'string','maxLength':300},
        },'additionalProperties':False,
    },
    'commercial_claims': {
        'type':'array',
        'items':{
            'type':'object',
            'properties':{
                'offer_id':S,
                'child_label':S,
            },
            'required':['offer_id'],
            'additionalProperties':False,
        },
        'maxItems':10,
    },
    'handoff_proposal': {
        'type':'object','properties':{
            'requested': {'type':'boolean'},'reason': {'type':'string','maxLength':300},
            'summary': {'type':'string','maxLength':2500},'client_consent': {'type':'boolean'},
            'trigger': {'type':'string','enum':['direct_human_request','ready_to_enroll','after_permission_granted',
                        'complex_case','documents_check','complaint','payment_issue','discount_review','other']},
        },'required':['requested'],'additionalProperties':False,
    },
}, ['reply','state_patch','handoff_proposal'])
TURN_SUBMISSION_TOOL['function']['description'] = (
    'Return exactly one complete turn: a natural customer-facing reply in Russian (feminine first person, '
    'warm EdPalm manager tone, no AI self-introduction, no limitation lists after each advantage), '
    'a state patch containing ONLY facts that changed in this turn, a per-child recommendation only when it '
    'appeared or changed, offer_id references for prices you state, and the handoff proposal. '
    'Do not assert that an action was executed. Keep unresolved objections and open questions.')

# Legacy tools remain available to compatibility callers and tests.
TOOLS=[CATALOG_TOOL,COMMERCIAL_TOOL,tool('get_customer_context',{}),UPDATE_TOOL,HANDOFF_TOOL]
# Structured one-call turn contract is the primary runtime path. Legacy tools
# remain for compatibility and specifically justified follow-up lookups.
TURN_TOOLS = [TURN_SUBMISSION_TOOL, CATALOG_TOOL, COMMERCIAL_TOOL, UPDATE_TOOL, HANDOFF_TOOL]

