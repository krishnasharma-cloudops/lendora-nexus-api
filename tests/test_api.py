import os, tempfile, unittest, uuid
from pathlib import Path

# Default tests use a disposable SQLite database. PG CI supplies an initialized DB.
_tmp=tempfile.TemporaryDirectory()
os.environ['SQLITE_PATH']=str(Path(_tmp.name)/'test.db')
os.environ['DEMO_TOKEN']='test-token-not-for-deployment'
from fastapi.testclient import TestClient
import main
H={'X-Demo-Token':os.environ['DEMO_TOKEN']}
class WorkflowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client=TestClient(main.app); cls.client.__enter__()
    @classmethod
    def tearDownClass(cls): cls.client.__exit__(None,None,None)
    def test_01_health_and_auth(self):
        self.assertEqual(self.client.get('/health/live').status_code,200)
        self.assertEqual(self.client.get('/health').status_code,200)
        self.assertEqual(self.client.get('/api/loans').status_code,401)
        self.assertEqual(self.client.get('/api/loans',headers=H).status_code,200)
    def test_02_seed(self):
        data=self.client.get('/api/dashboard/summary',headers=H).json()
        self.assertEqual(data['total'],24); self.assertEqual(data['total_amount'],7090000)
        self.assertEqual(data['statuses'],{'Submitted':7,'Under Review':8,'Approved':6,'Rejected':3})
    def test_03_invalid_customer(self):
        self.assertEqual(self.client.post('/api/customers',headers=H,json={'name':'Demo','email':'actual@invalid.test','city':'Noida'}).status_code,422)
    def test_04_complete_workflow(self):
        c=self.client
        email='qa-'+uuid.uuid4().hex[:8]+'@example.com'
        data={'name':'QA Synthetic','email':email,'city':'Noida'}
        x=c.post('/api/customers',headers=H,json=data);self.assertEqual(x.status_code,201)
        self.assertEqual(c.post('/api/customers',headers=H,json=data).status_code,409)
        loan=c.post('/api/loans',headers=H,json={'customer_id':x.json()['id'],'purpose':'Personal','amount':150000,'monthly_income':50000,'tenure_months':24});self.assertEqual(loan.status_code,201)
        path='/api/loans/'+loan.json()['id']
        self.assertEqual(c.post(path+'/status',headers=H,json={'status':'Approved'}).status_code,409)
        for kind in main.KINDS:self.assertEqual(c.post(path+'/documents',headers=H,json={'kind':kind}).status_code,200)
        self.assertEqual(c.post(path+'/status',headers=H,json={'status':'Under Review'}).status_code,200)
        self.assertEqual(c.post(path+'/status',headers=H,json={'status':'Approved'}).status_code,409)
        for kind in main.KINDS:self.assertEqual(c.post(path+'/documents/'+kind+'/verify',headers=H,json={}).status_code,200)
        self.assertEqual(c.post(path+'/status',headers=H,json={'status':'Approved'}).status_code,200)
        result=c.get(path,headers=H).json();self.assertEqual(result['loan']['status'],'Approved');self.assertTrue(all(d['verified'] for d in result['documents']));self.assertGreaterEqual(len(result['events']),9)
        self.assertEqual(c.post(path+'/status',headers=H,json={'status':'Rejected'}).status_code,409)
    def test_05_rejection(self):
        c=self.client
        x=c.get('/api/customers',headers=H).json()[0]
        loan=c.post('/api/loans',headers=H,json={'customer_id':x['id'],'purpose':'Education','amount':100000,'monthly_income':40000,'tenure_months':12})
        path='/api/loans/'+loan.json()['id'];self.assertEqual(c.post(path+'/status',headers=H,json={'status':'Under Review'}).status_code,200)
        self.assertEqual(c.post(path+'/status',headers=H,json={'status':'Rejected'}).status_code,200)
        self.assertEqual(c.get(path,headers=H).json()['loan']['status'],'Rejected')
if __name__=='__main__': unittest.main()
