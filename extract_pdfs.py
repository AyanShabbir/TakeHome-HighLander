
# Highland Take-home Assignment

# Goal: Extract info from PDFs and see which one is latest
# Option A: Try to find the most recent version per set
# Option B: Uses metadata first, then content scoring if needed


import fitz
import re
import json
import hashlib
from dateutil import parser
from pathlib import Path
from difflib import SequenceMatcher
from collections import Counter

PDF_FOLDER = "./pdfs"


# Helper f()'s for Content Scoring

def simhash(text, bits=64):
    tokens = re.findall(r'\w+', text.lower())
    freqs = Counter(tokens)
    v = [0] * bits
    for t, f in freqs.items():
        h = int(hashlib.md5(t.encode()).hexdigest(), 16)
        for i in range(bits):
            if h & (1 << i):
                v[i] += f
            else:
                v[i] -= f
    hsh = 0
    for i in range(bits):
        if v[i] > 0:
            hsh |= (1 << i)
    return hsh

def compare_docs(d1, d2):
    t1 = d1.get("rawText", "")
    t2 = d2.get("rawText", "")
    
    r = SequenceMatcher(None, t1, t2).ratio() if t1 and t2 else 0.0

    n1 = re.sub(r'\s+', ' ', t1).strip().lower()
    n2 = re.sub(r'\s+', ' ', t2).strip().lower()
    r2 = SequenceMatcher(None, n1, n2).ratio() if n1 and n2 else 0.0

    # paragraph similarity
    paras1 = d1.get("paragraphs", [])
    paras2 = d2.get("paragraphs", [])
    r3 = 0.0
    if len(paras1) == len(paras2) and paras1:
        r3 = sum(SequenceMatcher(None, p1.get("text",""), p2.get("text","")).ratio() 
                 for p1, p2 in zip(paras1, paras2)) / len(paras1)
        
    
    struct = 0.0
    struct += 0.5 if len(paras1) == len(paras2) else 0.0
    struct += 0.5 if len(d1.get("images", [])) == len(d2.get("images", [])) else 0.0

    #simhash
    h1, h2 = simhash(t1), simhash(t2)
    hamming = bin(h1 ^ h2).count('1')
    simhash_score = max(0, 1.0 - (hamming / 64.0))

    #weighted average
    weights = [0.3, 0.25, 0.2, 0.1, 0.1, 0.05]
    scores = [r, r2, r3, struct, simhash_score, 1.0 if hashlib.sha256(t1.encode()).hexdigest() == hashlib.sha256(t2.encode()).hexdigest() else 0.0]
    total = sum(w * s for w, s in zip(weights, scores)) / sum(weights)
    return total


def doc_completeness(doc):
    pts = 0.0
    paras = doc.get("paragraphs", [])
    pts += min(len(paras)/3.0, 1.0)*0.3
    total_len = sum(len(p.get("text","")) for p in paras)
    pts += min(total_len/1000.0, 1.0)*0.4
    imgs = len(doc.get("images", []))
    pts += min(imgs/2.0, 1.0)*0.2
    if doc.get("revisionDate"):
        pts += 0.05
    if doc.get("revisionNumber"):
        pts += 0.05
    return pts


def combined_score(doc, all_docs):
    others = [d for d in all_docs if d["fileName"] != doc["fileName"]]
    if not others:
        return 50.0
    dissim = [1.0 - compare_docs(doc, o) for o in others]
    avg = sum(dissim)/len(dissim)
    comp = doc_completeness(doc)
    return avg*70 + comp*30


#PDF extraction

def extract_text(file_path):
    doc = fitz.open(file_path)
    text = ""
    for page in doc:
        text += page.get_text()
    doc.close()
    return text


def extract_paragraphs(text):
    paras = []
    for m in re.finditer(r"(Paragraph\s+\d)(.*?)(?=Paragraph\s+\d|$)", text, re.DOTALL|re.IGNORECASE):
        paras.append({"title": m.group(1).strip(), "text": m.group(2).strip()})
    return paras


def extract_revision_number(text):
    m = re.search(r"(?:Rev\.?|Revision|Version)\s*[:.]?\s*([A-Za-z0-9]+)", text, re.IGNORECASE)
    return m.group(1).strip() if m else None


def extract_revision_date(text):
    m = re.search(r"(\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b|\b\w+\s+\d{1,2},?\s+\d{4}\b)", text)
    if not m:
        return None
    try:
        return parser.parse(m.group(1)).date().isoformat()
    except:
        return None


def count_images(doc):
    imgs = []
    for i in range(len(doc)):
        for img in doc.get_page_images(i):
            imgs.append({"exists": True})
    return imgs if imgs else []


def extract_from_pdf(file_path):
    text = extract_text(file_path)
    doc = fitz.open(file_path)
    paras = extract_paragraphs(text)
    imgs = count_images(doc)
    doc.close()
    return {
        "fileName": Path(file_path).name,
        "revisionDate": extract_revision_date(text),
        "revisionNumber": extract_revision_number(text),
        "paragraphs": paras,
        "images": imgs,
        "rawText": text
    }



# Document Analysis


def most_recent(docs):
    rev_dates = {d["revisionDate"] for d in docs}
    rev_nums = {d["revisionNumber"] for d in docs}
    meta_same = len(rev_dates)==1 and len(rev_nums)==1
    if not meta_same:
        def score_meta(d):
            rn = int(re.sub(r"\D","", d["revisionNumber"] or "0"))
            try:
                rd = parser.parse(d["revisionDate"]).timestamp()
            except:
                rd = 0
            return (rn, rd)
        best = max(docs, key=score_meta)
        return {
            "status":"selected",
            "fileName":best["fileName"],
            "revisionDate":best["revisionDate"],
            "revisionNumber":best["revisionNumber"],
            "metadataIdentical": False,
            "combinedScoringUsed": False,
            "reason": "Metadata differs; selected based on revision"
        }
    
    # Combined scoring
    scores = {d["fileName"]: combined_score(d, docs) for d in docs}
    best_file = max(scores, key=scores.get)
    best_score = scores[best_file]
    tied = [f for f,s in scores.items() if abs(s-best_score)<0.01]
    if len(tied)>1:
        return {
            "status":"undetermined",
            "reason":"Metadata identical; combined scoring inconclusive",
            "metadataIdentical": True,
            "combinedScoringUsed": True,
            "scoreBreakdown": scores,
            "tiedDocuments": tied
        }
    best_doc = next(d for d in docs if d["fileName"]==best_file)
    return {
        "status":"selected",
        "fileName":best_doc["fileName"],
        "revisionDate":best_doc["revisionDate"],
        "revisionNumber":best_doc["revisionNumber"],
        "metadataIdentical": True,
        "combinedScoringUsed": True,
        "scoreBreakdown": scores,
        "reason":"Metadata is identical, combined scoring identifies most changed doc"
    }


def group_documents(docs):
    groups = []
    used=set()
    gid=65
    for i,d1 in enumerate(docs):
        if i in used:
            continue
        grp=[d1]
        used.add(i)
        for j,d2 in enumerate(docs):
            if j in used:
                continue
            if compare_docs(d1,d2)>0.92:
                grp.append(d2)
                used.add(j)
        groups.append({"groupId":chr(gid),"documents":grp,"isIdentical":len(grp)>1})
        gid+=1
    return groups

def split_into_sets(pdf_files):
    sets={}
    for f in pdf_files:
        m=re.match(r"([A-Za-z])", f.stem)
        set_id = m.group(1).upper() if m else "DEFAULT"
        if set_id not in sets:
            sets[set_id]=[]
        sets[set_id].append(f)
    return sets



def main():
    files = sorted(Path(PDF_FOLDER).glob("*.pdf"))
    if not files:
        print("No PDFs in folder", PDF_FOLDER)
        return
    sets = split_into_sets(files)
    output={"sets":[]}
    for sid, fset in sets.items():
        docs = [extract_from_pdf(str(f)) for f in fset]
        groups = group_documents(docs)
        res = most_recent(docs)
        
        for d in docs:
            d.pop("rawText", None)
        for g in groups:
            for d in g["documents"]:
                d.pop("rawText", None)
        if res["status"]=="undetermined":
            set_result={
                "status":"undetermined",
                "reason":res["reason"],
                "tiedDocuments":res.get("tiedDocuments",[]),
                "scoreBreakdown":res.get("scoreBreakdown")
            }
        else:
            set_result={
                "status":"selected",
                "fileName":res["fileName"],
                "revisionDate":res["revisionDate"],
                "revisionNumber":res["revisionNumber"],
                "metadataIdentical":res.get("metadataIdentical"),
                "combinedScoringUsed":res.get("combinedScoringUsed"),
                "reason":res.get("reason"),
                "scoreBreakdown":res.get("scoreBreakdown")
            }
        output["sets"].append({
            "setId":sid,
            "documents":docs,
            "groups":groups,
            "result":set_result
        })
    with open("output.json","w",encoding="utf-8") as f:
        json.dump(output,f,indent=2,ensure_ascii=False)
    print("Saved output.json. Processed",len(output["sets"]),"sets.")

if __name__=="__main__":
    main()
