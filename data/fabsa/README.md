# FABSA derived benchmark corpus

Publisher: Chattermill Analytics, https://huggingface.co/datasets/chattermill/fabsa
Public dataset card declares MIT. Original parquet and dataset_infos.json were retrieved
from the publisher's repository and numeric label mapping was taken from dataset_infos.json.
See provenance.json for the original URL and SHA-256, and labels.json for the mapping.
The selected release contains 10,000 review texts with human aspect/polarity annotations.
It is not the larger alternate mirror or an official split.

Citation: Kontonatsios, G., Clive, J., Harrison, G., Metcalfe, T., Sliwiak, P.,
Tahir, H., & Ghose, A. (2023). FABSA: An aspect-based sentiment analysis dataset
of user reviews. Neurocomputing, 562, 126867.
https://doi.org/10.1016/j.neucom.2023.126867

The gzip JSONL is a derived copy. Original review identifiers removed; best-effort
email and numeric token masking applied; aspect labels, numeric organization groups,
industry and source preserved. Other personal identifiers may remain. Avoid
republishing raw reviews in a public demo; confirm distribution rights and
privacy separately before external deployment. Dataset license is separate from
any project's source code licensing. See https://huggingface.co/datasets/chattermill/fabsa/tree/main
for the upstream MIT license declaration.

Rows are deduplicated in aspects.py; cross-organization same-normalized-text
groups and conflicting annotation groups are excluded instead of leaking between
train and test. The organization's numeric ID only determines the split, not a
model feature. No data download or parquet dependencies are required at runtime.
