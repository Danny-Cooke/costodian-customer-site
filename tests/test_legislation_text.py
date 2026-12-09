"""The words of an Act are taken out of legislation.gov.uk's XML as the law reads now, one passage to a provision."""

import importlib.util
import pathlib
import xml.etree.ElementTree as ET

TOOL = pathlib.Path(__file__).resolve().parent.parent / "tools" / "legislation_text.py"
spec = importlib.util.spec_from_file_location("legislation_text", TOOL)
legislation_text = importlib.util.module_from_spec(spec)
spec.loader.exec_module(legislation_text)

ACT = "http://www.legislation.gov.uk/ukpga/2099/1"
XML = f"""<Legislation xmlns="http://www.legislation.gov.uk/namespaces/legislation">
<Primary><Body>
<P1group><Title>Welfare of the child.</Title>
<P1 DocumentURI="{ACT}/section/1"><Pnumber><CommentaryRef Ref="c1"/>1</Pnumber><P1para>
<P2 DocumentURI="{ACT}/section/1/1"><Pnumber>1</Pnumber><P2para><Text>When a court decides—</Text>
<P3 DocumentURI="{ACT}/section/1/1/a"><Pnumber>a</Pnumber><P3para><Text>the upbringing of a child,</Text></P3para></P3>
<Text>the child's welfare is <Substitution>paramount</Substitution>.</Text></P2para></P2>
<P2 DocumentURI="{ACT}/section/1/2"><Pnumber>2</Pnumber><P2para><Text>. . . . . . .</Text></P2para></P2>
</P1para></P1></P1group>
<P1group Match="false" RestrictEndDate="2011-04-01"><Title>An old version.</Title>
<P1 DocumentURI="{ACT}/section/2"><Pnumber>2</Pnumber><P1para><Text>No longer the law.</Text></P1para></P1></P1group>
<P1group Status="Repealed"><Title/>
<P1 DocumentURI="{ACT}/section/3"><Pnumber>3</Pnumber><P1para><Text>Repealed words.</Text></P1para></P1></P1group>
<P1group><Title>Amendment of another Act.</Title>
<P1 DocumentURI="{ACT}/section/4"><Pnumber>4</Pnumber><P1para><Text>In section 9 of the Other Act, for "x" substitute <InlineAmendment>"y"</InlineAmendment>.</Text></P1para></P1></P1group>
</Body>
<Schedules><Schedule><TitleBlock><Title>Financial provision</Title></TitleBlock>
<ScheduleBody><P1 DocumentURI="{ACT}/schedule/1/paragraph/2"><Pnumber>2</Pnumber><P1para><Text>An order for payments.</Text></P1para></P1></ScheduleBody>
</Schedule></Schedules>
<Commentaries><Commentary id="c1"><Para><Text>Words substituted by an editor's note.</Text></Para></Commentary></Commentaries>
</Primary></Legislation>"""


def made(limit=1400):
    return legislation_text.passages(ET.fromstring(XML), limit)


def test_each_provision_in_force_is_a_passage_labelled_as_the_act_numbers_it():
    passages = made()
    assert [one["label"] for one in passages] == ["section 1", "Schedule 1, paragraph 2"]
    assert (
        passages[0]["text"]
        == "Section 1: Welfare of the child\n(1) When a court decides—\n(a) the upbringing of a child,\nthe child's welfare is paramount."
    )
    assert passages[1]["text"] == "Schedule 1, paragraph 2: Financial provision\nAn order for payments."


def test_editorial_notes_old_versions_repeals_and_amendments_of_other_acts_are_left_out():
    text = " ".join(one["text"] for one in made())
    for absent in ("editor's note", "No longer the law", "Repealed words", "Other Act", ". . ."):
        assert absent not in text


def test_a_long_provision_is_cut_where_a_numbered_part_ends_and_keeps_its_label():
    passages = made(limit=60)
    assert [one["label"] for one in passages][:2] == ["section 1", "section 1"]
    assert passages[1]["text"].startswith("Section 1: Welfare of the child (continued)\n")
    assert [one["n"] for one in passages] == list(range(1, len(passages) + 1))
