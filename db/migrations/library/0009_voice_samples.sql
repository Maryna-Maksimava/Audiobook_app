-- Where the 5 s sample of each seeded voice lives in the shared storage. The files are made on the machine
-- with the model (`make voice-samples`, ab_tts/samples.py); until then `GET /voices` gives no sample_url,
-- because `library` offers a sample only when its file exists.
update voice v set sample_key = 'voices/' || m.code || '/' || v.code || '.m4a'
from tts_model m where m.id = v.model_id and v.sample_key is null;
