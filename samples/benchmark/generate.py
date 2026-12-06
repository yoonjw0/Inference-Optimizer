"""Regenerate only the shipped synthetic corpus and case lists."""
from pathlib import Path
import json
import struct
import zlib

ROOT = Path(__file__).resolve().parents[2]


def diagram():
    # Two rows of tray positions. The answer is only encoded in the image.
    w, h = 540, 240
    buf = bytearray([246, 248, 251] * w * h)
    for row, active in enumerate([3, 2]):
        for col in range(5):
            color = bytes((225, 99, 33) if col < active else (170, 181, 195))
            for y in range(30+row*105, 105+row*105):
                offset = 3*(y*w+25+col*102)
                buf[offset:offset+225] = color*75
    def chunk(kind, data):
        return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data))
    rows = b"".join(b"\0"+buf[i:i+w*3] for i in range(0,len(buf),w*3))
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">2I5B",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(rows))+chunk(b"IEND",b"")


def write(name, rows):
    (ROOT/"samples/benchmark/cases"/f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rows))


def main():
    qa, faq, stable, rotated = [], [], [], []
    for i in range(10):
        code = f"TRV{i:02}"
        values = [f"{(i+8)*10000}원",f"심사위원{i+1}호",f"대체확인서{i+11}호"]
        labels = ["숙박한도", "초과승인자", "분실증빙"]
        history = []
        for variant in range(3):
            doc = f"{code}V{variant}.md"
            # Same facts, different leading context. Ensure chunks fit the sample index's 2400-char window.
            intro = "\n".join(f"{code} 부록 {variant+1} 양식 {n:02}은 출장 기록 대조에 사용한다." for n in range(36))
            body = intro+"\n"+"\n".join(f"{k} = {v}" for k,v in zip(labels,values))
            (ROOT/"samples/benchmark/documents"/doc).write_text(body+"\n")
        for turn,(key,value) in enumerate(zip(labels,values),1):
            prompt = f"{code}의 {key} 값만 알려줘."
            doc = f"{code}V0.md"
            row = dict(id=f"{code}-{turn}", question=prompt,answer=value,source=doc,query=f"{code}V0", turn=turn)
            qa.append(row)
            faq.append(dict(row, id="faq-"+row["id"], field=key, entity=code))
            stable.append(dict(row, history=list(history)))
            varying = f"{code}V{turn-1}"
            rotated.append(dict(row, query=varying, source=varying+".md", history=list(history)))
            history.extend([{"role":"user","content":prompt},{"role":"assistant","content":value}])
    for name, rows in [("qa",qa),("faq",faq),("prefix",stable),("rotated",rotated)]:
        write(name,rows)
    write("unknown",[dict(id="absent",question="ZXMISSING 제타행성은?",answer="UNKNOWN",source="")])
    (ROOT/"samples/benchmark/documents"/"tray.png").write_bytes(diagram())
    (ROOT/"samples/benchmark/documents"/"tray.caption.txt").write_text("작업대 트레이 도면. 두 줄의 사각 슬롯에서 주황색은 사용 중, 회색은 비어 있다.")
    write("vision",[dict(id="tray-top",question="트레이 그림 윗줄에 사용 중인 슬롯은 몇 개인가? 숫자만 답해.",image="tray.png",answer="3",source="tray.png"),
                    dict(id="tray-bottom",question="트레이 그림 아랫줄에 사용 중인 슬롯은 몇 개인가? 숫자만 답해.",image="tray.png",answer="2",source="tray.png")])
    (ROOT/"samples/benchmark/documents"/"warmup.md").write_text("별도 워밍업 문서\n준비코드 = READY\n")


if __name__ == "__main__":
    main()
