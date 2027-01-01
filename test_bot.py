#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""اختبارات شاملة لجميع أنظمة بوت ماتركس الخليجي (bot.py) باستخدام Mock لتيليجرام."""

import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

# تهيئة مسار قاعدة بيانات مؤقتة قبل استيراد bot
_TMP_DIR = tempfile.mkdtemp(prefix="matrix_test_")
os.environ["DB_PATH"] = os.path.join(_TMP_DIR, "test_matrix.db")

import bot as wb  # noqa: E402
from telebot import types  # noqa: E402


def make_user(uid: int, first_name: str = "أحمد", username: str = "", is_bot: bool = False) -> types.User:
    u = types.User(id=uid, is_bot=is_bot, first_name=first_name, username=username or None)
    return u


def make_chat(cid: int, ctype: str = "supergroup", title: str = "قروب النشامى") -> types.Chat:
    return types.Chat(id=cid, type=ctype, title=title)


def make_msg(
    text: str = "",
    uid: int = 11111,
    first_name: str = "سعود",
    username: str = "",
    chat_id: int = -100123456,
    chat_type: str = "supergroup",
    msg_id: int = 100,
    reply_to: types.Message | None = None,
    content_type: str = "text",
    entities: list | None = None,
    forward_date: int | None = None,
    sender_chat: types.Chat | None = None,
    via_bot: types.User | None = None,
    new_chat_members: list | None = None,
) -> types.Message:
    m = MagicMock(spec=types.Message)
    m.message_id = msg_id
    m.chat = make_chat(chat_id, chat_type)
    m.from_user = make_user(uid, first_name, username)
    m.text = text if content_type == "text" else None
    m.caption = None
    m.content_type = content_type
    m.reply_to_message = reply_to
    m.entities = entities or []
    m.caption_entities = []
    m.forward_date = forward_date
    m.forward_origin = None
    m.sender_chat = sender_chat
    m.via_bot = via_bot
    m.reply_markup = None
    m.new_chat_members = new_chat_members
    m.photo = [SimpleNamespace(file_id="photo_123")] if content_type == "photo" else None
    m.dice = SimpleNamespace(value=6) if content_type == "dice" else None
    return m


def make_cb(data: str, uid: int, first_name: str, username: str, msg: types.Message) -> types.CallbackQuery:
    cb = MagicMock(spec=types.CallbackQuery)
    cb.id = "cb_123"
    cb.data = data
    cb.from_user = make_user(uid, first_name, username)
    cb.message = msg
    return cb


class WaadBotFullTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.mock_tb = MagicMock()
        cls.mock_tb.send_message.side_effect = lambda cid, txt, **kw: make_msg(txt, chat_id=cid, msg_id=999)
        cls.mock_tb.edit_message_text.return_value = make_msg("edited")
        cls.mock_tb.delete_message.return_value = True
        cls.mock_tb.answer_callback_query.return_value = True
        cls.mock_tb.send_dice.return_value = make_msg(content_type="dice")
        cls.mock_tb.get_user_profile_photos.return_value = SimpleNamespace(total_count=0, photos=[])
        cls.mock_tb.create_chat_invite_link.return_value = SimpleNamespace(invite_link="https://t.me/+TestInvite")

        # المشرف الافتراضي في القروب: المالك 20001، الأدمن 20002
        cls.mock_tb.get_chat_administrators.return_value = [
            SimpleNamespace(user=make_user(20001, "راشد", "rashed"), status="creator"),
            SimpleNamespace(user=make_user(20002, "خالد", "khaled"), status="administrator"),
        ]

        wb.bot = cls.mock_tb
        wb.BOT_ID = 888888
        wb.BOT_USERNAME = "WaadTestBot"

    def setUp(self) -> None:
        self.mock_tb.reset_mock()
        wb.ADMIN_CACHE.clear()
        wb.FLOOD_TRACKER.clear()
        wb.ANTI_NUKE_TRACKER.clear()
        wb.ACTIVE_TRIVIA.clear()

    def test_01_developer_info_and_modern_buttons(self) -> None:
        self.assertEqual(wb.DEV_ID, 9067857838)
        self.assertEqual(wb.DEV_USERNAME, "vuyus")
        self.assertEqual(wb.DEV_CHANNEL, "TepthonArab")

        btn_styled = wb.ikb("اختبار", callback_data="x", style="primary")
        payload = json.loads(btn_styled.to_json())
        self.assertEqual(payload["style"], "primary")

        btn_copy = wb.ikb("نسخ", copy_text="9067857838", style="success")
        payload_copy = json.loads(btn_copy.to_json())
        self.assertEqual(payload_copy["copy_text"]["text"], "9067857838")
        self.assertEqual(payload_copy["style"], "success")

    def test_02_arabic_normalizer_and_duration(self) -> None:
        self.assertEqual(wb.norm_ar("إلغاء حظر أَحمَدْ"), "الغاء حظر احمد")
        self.assertEqual(wb.norm_ar("همسة"), wb.norm_ar("همسه"))
        self.assertEqual(wb.parse_duration_ar("10د"), 600)
        self.assertEqual(wb.parse_duration_ar("2س"), 7200)
        self.assertEqual(wb.parse_duration_ar("1ي"), 86400)

    def test_03_activation_locks_and_protection_engine(self) -> None:
        cid = -1005001
        # تفعيل القروب بواسطة المالك
        m_act = make_msg("تفعيل", uid=20001, first_name="راشد", chat_id=cid)
        wb.process_text_commands(m_act)
        grp = wb.db.ensure_group(cid)
        self.assertEqual(grp["activated"], 1)

        # قفل الروابط، المعرفات، السب، القنوات، التعديل
        for cmd in ("قفل الروابط", "قفل المعرفات", "قفل السب", "قفل القنوات", "قفل التعديل", "منع نصاب"):
            wb.process_text_commands(make_msg(cmd, uid=20002, first_name="خالد", chat_id=cid))

        # عضو عادي يرسل رابط -> يجب حذفه (True)
        m_link = make_msg("ادخلوا هنا https://example.com", uid=30001, first_name="عادي", chat_id=cid)
        self.assertTrue(wb.enforce_protection(m_link))
        self.mock_tb.delete_message.assert_called()

        # عضو عادي يرسل كلمة ممنوعة مخصصة -> يجب حذفه
        m_bad = make_msg("انت نصاب كبير", uid=30001, first_name="عادي", chat_id=cid)
        self.assertTrue(wb.enforce_protection(m_bad))

        # عضو عادي يرسل رسالة باسم قناة -> يحذف
        m_ch = make_msg("اعلان قناة", uid=136817688, chat_id=cid, sender_chat=make_chat(-100999, "channel", "قناة"))
        self.assertTrue(wb.enforce_protection(m_ch))

        # رفع العضو 30001 إلى مميز -> يعفى من الأقفال!
        reply_m = make_msg("هلا", uid=30001, first_name="عادي", chat_id=cid)
        wb.process_text_commands(make_msg("رفع مميز", uid=20002, first_name="خالد", chat_id=cid, reply_to=reply_m))
        self.assertFalse(wb.enforce_protection(m_link))

        # فتح الروابط
        wb.process_text_commands(make_msg("فتح الروابط", uid=20002, chat_id=cid))
        self.assertFalse(wb.db.get_lock(cid, "links"))

    def test_04_moderation_warns_mute_and_antinuke(self) -> None:
        cid = -1005002
        wb.process_text_commands(make_msg("تفعيل", uid=20001, chat_id=cid))
        target_m = make_msg("سلام", uid=30005, first_name="نواف", username="nawaf", chat_id=cid)

        # 3 تحذيرات تسبب كتم تلقائي
        for _ in range(3):
            wb.process_text_commands(make_msg("تحذير", uid=20002, chat_id=cid, reply_to=target_m))
        self.assertTrue(wb.db.is_muted(cid, 30005))
        self.assertTrue(wb.enforce_protection(make_msg("اسولف", uid=30005, first_name="نواف", username="nawaf", chat_id=cid)))

        # فحص قائمة المكتومين ثم فك الكتم
        wb.process_text_commands(make_msg("المكتومين", uid=20002, chat_id=cid))
        self.assertIn("نواف", self.mock_tb.send_message.call_args[0][1])
        wb.process_text_commands(make_msg("الغاء كتم @nawaf", uid=20002, chat_id=cid))
        self.assertFalse(wb.db.is_muted(cid, 30005))

        # كشف عضو بالأيدي + لقب
        wb.process_text_commands(make_msg("كشف 30005", uid=20002, chat_id=cid))
        kashf_txt = self.mock_tb.send_message.call_args[0][1]
        self.assertIn("☆┊", kashf_txt)
        self.assertIn("30005", kashf_txt)

        # اختبار حماية التصفية Anti-Nuke (مشرف يطرد 4 أعضاء خلال ثوانٍ)
        for idx in range(4):
            upd = SimpleNamespace(
                chat=make_chat(cid),
                from_user=make_user(20002, "خالد"),
                old_chat_member=SimpleNamespace(status="member"),
                new_chat_member=SimpleNamespace(status="kicked"),
            )
            wb.handle_chat_member_update(upd)
        self.mock_tb.promote_chat_member.assert_called()

    def test_05_bank_and_economy(self) -> None:
        cid = -1005003
        wb.process_text_commands(make_msg("تفعيل", uid=20001, chat_id=cid))

        # إنشاء حسابين عن طريق الأوامر والضغط على أزرار البنك
        m1 = make_msg("انشاء حساب بنكي", uid=40001, first_name="فهد", username="fahad", chat_id=cid)
        wb.process_text_commands(m1)
        wb.handle_callback(make_cb("bank:create:40001:rajhi", 40001, "فهد", "fahad", m1))

        m2 = make_msg("انشاء حساب بنكي", uid=40002, first_name="سلطان", username="sultan", chat_id=cid)
        wb.process_text_commands(m2)
        wb.handle_callback(make_cb("bank:create:40002:inma", 40002, "سلطان", "sultan", m2))

        acc1 = wb.get_bank_account(40001)
        acc2 = wb.get_bank_account(40002)
        self.assertEqual(acc1["balance"], 1500)
        self.assertEqual(acc2["balance"], 1500)

        # تحويل 500 من فهد إلى سلطان
        wb.process_text_commands(make_msg("تحويل 500 @sultan", uid=40001, first_name="فهد", chat_id=cid))
        self.assertEqual(wb.get_bank_account(40001)["balance"], 1000)
        self.assertEqual(wb.get_bank_account(40002)["balance"], 1990)  # 500 - 2% (10)

        # شراء درع حماية من المتجر
        wb.handle_callback(make_cb("shop:buy:40002:shield", 40002, "سلطان", "sultan", m2))
        self.assertEqual(wb.get_bank_account(40002)["balance"], 490)
        self.assertGreater(wb.get_bank_account(40002)["shield_until"], wb.now_ts())

        # راتب وبخشيش وتوب الفلوس
        wb.process_text_commands(make_msg("راتب", uid=40001, chat_id=cid))
        self.assertGreater(wb.get_bank_account(40001)["balance"], 1000)
        wb.process_text_commands(make_msg("توب الفلوس", uid=40001, chat_id=cid))

    def test_06_marriage_whisper_bio_and_replies(self) -> None:
        cid = -1005004
        wb.process_text_commands(make_msg("تفعيل", uid=20001, chat_id=cid))
        wb.create_bank_account(50001, "بنك الراجحي")
        wb.create_bank_account(50002, "بنك الأهلي")

        # خطبة وزواج
        bride_msg = make_msg("هلا", uid=50002, first_name="سارة", username="sara", chat_id=cid)
        prop_msg = make_msg("زواج 500", uid=50001, first_name="طلال", username="talal", chat_id=cid, reply_to=bride_msg)
        wb.process_text_commands(prop_msg)
        wb.handle_callback(make_cb("mar:acc:50001:50002:500", 50002, "سارة", "sara", prop_msg))

        mar = wb.get_user_marriage(cid, 50001)
        self.assertIsNotNone(mar)
        self.assertEqual(wb.get_bank_account(50001)["balance"], 1000)
        self.assertEqual(wb.get_bank_account(50002)["balance"], 2000)

        # طلاق
        wb.handle_callback(make_cb(f"mar:div:{mar['id']}:50001", 50001, "طلال", "talal", prop_msg))
        self.assertIsNone(wb.get_user_marriage(cid, 50001))

        # همسة سرية: لا تفتح إلا لصاحبها!
        wb.process_text_commands(make_msg("همسة سر بيننا", uid=50001, first_name="طلال", chat_id=cid, reply_to=bride_msg))
        wsp_markup = self.mock_tb.send_message.call_args[1]["reply_markup"]
        wsp_cb_data = wsp_markup.keyboard[0][0].callback_data

        # شخص ثالث ملقوف
        wb.handle_callback(make_cb(wsp_cb_data, 50099, "ملقوف", "nosy", prop_msg))
        self.assertIn("ملقوف", self.mock_tb.answer_callback_query.call_args[1]["text"])

        # المستهدفة سارة
        wb.handle_callback(make_cb(wsp_cb_data, 50002, "سارة", "sara", prop_msg))
        self.assertIn("سر بيننا", self.mock_tb.answer_callback_query.call_args[1]["text"])

        # رد مخصص سطر واحد + نداء البوت باسم ماتركس + حفظ بايو
        wb.process_text_commands(make_msg("اضف رد هلا ماتركس | لبى قلبك منور!", uid=20002, chat_id=cid))
        wb.process_text_commands(make_msg("هلا ماتركس", uid=50001, chat_id=cid))
        self.assertIn("لبى قلبك", self.mock_tb.send_message.call_args[0][1])
        wb.process_text_commands(make_msg("ماتركس", uid=50001, chat_id=cid))
        self.assertTrue(self.mock_tb.send_message.called)

        wb.process_text_commands(make_msg("حفظ بايو هذا بايو خليجي فخم للتجربة", uid=50001, chat_id=cid))
        wb.process_text_commands(make_msg("بايو عشوائي", uid=50001, chat_id=cid))

    def test_07_games_xo_roulette_trivia_and_panels(self) -> None:
        cid = -1005005
        wb.process_text_commands(make_msg("تفعيل", uid=20001, chat_id=cid))
        wb.create_bank_account(60001, "بنك الراجحي")

        # XO ضد البوت
        m_xo = make_msg("xo", uid=60001, first_name="نايف", chat_id=cid)
        wb.process_text_commands(m_xo)
        xo_mk = self.mock_tb.send_message.call_args[1]["reply_markup"]
        cb0 = xo_mk.keyboard[0][0].callback_data
        wb.handle_callback(make_cb(cb0, 60001, "نايف", "naif", m_xo))
        gid = cb0.split(":")[2]
        self.assertEqual(wb.XO_GAMES[gid]["board"][0], "X")

        # لعبة سرعة وإجابة صحيحة تكسب جائزة
        wb.process_text_commands(make_msg("اسرع", uid=60001, chat_id=cid))
        ans = wb.ACTIVE_TRIVIA[cid]["display_answer"]
        wb.process_text_commands(make_msg(ans, uid=60001, first_name="نايف", chat_id=cid))
        self.assertEqual(wb.get_bank_account(60001)["balance"], 1850)

        # لوحة الإعدادات التفاعلية + الأوامر + لوحة المطور
        m_set = make_msg("الاعدادات", uid=20001, chat_id=cid)
        wb.process_text_commands(m_set)
        wb.handle_callback(make_cb("panel:locks:0", 20001, "راشد", "rashed", m_set))
        wb.handle_callback(make_cb("panel:tgl:links:0", 20001, "راشد", "rashed", m_set))
        self.assertTrue(wb.db.get_lock(cid, "links"))

        m_dev = make_msg("لوحة المطور", uid=wb.DEV_ID, first_name="المطور", username="vuyus", chat_id=wb.DEV_ID, chat_type="private")
        wb.process_text_commands(m_dev)
        self.assertIn("9067857838", self.mock_tb.send_message.call_args[0][1])

        # اختبار همسة الإنلاين
        iq = SimpleNamespace(id="iq_1", query="@sara سر خطير", from_user=make_user(60001, "نايف"))
        wb.handle_inline_whisper(iq)
        self.mock_tb.answer_inline_query.assert_called()

    def test_08_captcha_bots_roulette_rps_and_source(self) -> None:
        cid = -1005006
        wb.process_text_commands(make_msg("تفعيل", uid=20001, chat_id=cid))
        wb.process_text_commands(make_msg("فتح التحقق", uid=20002, chat_id=cid))
        wb.process_text_commands(make_msg("تعيين اسم البوت رعد", uid=20001, chat_id=cid))
        self.assertEqual(wb.db.ensure_group(cid)["bot_name"], "رعد")

        # دخول عضو جديد مع تفعيل الكابتشا ثم ضغطه لزر التحقق
        new_u = make_user(70001, "ماجد", "majed")
        join_m = make_msg("", uid=70001, chat_id=cid, content_type="new_chat_members", new_chat_members=[new_u])
        wb.handle_new_members(join_m)
        self.assertTrue(wb.enforce_protection(make_msg("سلام", uid=70001, chat_id=cid)))
        wb.handle_callback(make_cb("cap:70001", 70001, "ماجد", "majed", join_m))
        self.assertFalse(wb.enforce_protection(make_msg("سلام الحين", uid=70001, chat_id=cid)))

        # إضافة بوت من عضو عادي -> يطرد فوراً
        rogue_bot = make_user(70099, "سبام بوت", "spambot", is_bot=True)
        add_bot_m = make_msg("", uid=70001, chat_id=cid, content_type="new_chat_members", new_chat_members=[rogue_bot])
        wb.handle_new_members(add_bot_m)
        self.mock_tb.ban_chat_member.assert_any_call(cid, 70099)

        # روليت
        wb.create_bank_account(70001, "بنك الراجحي")
        wb.create_bank_account(70002, "بنك الأهلي")
        m_rl = make_msg("روليت", uid=70001, first_name="ماجد", chat_id=cid)
        wb.process_text_commands(m_rl)
        rl_mk = self.mock_tb.send_message.call_args[1]["reply_markup"]
        rl_gid = rl_mk.keyboard[0][0].callback_data.split(":")[2]
        wb.handle_callback(make_cb(f"rl:join:{rl_gid}", 70002, "سلمان", "salman", m_rl))
        wb.handle_callback(make_cb(f"rl:spin:{rl_gid}", 70001, "ماجد", "majed", m_rl))
        self.assertNotIn(rl_gid, wb.ROULETTE_GAMES)

        # حجر ورقة مقص ضد البوت
        m_rps = make_msg("حجر", uid=70001, first_name="ماجد", chat_id=cid)
        wb.process_text_commands(m_rps)
        rps_mk = self.mock_tb.send_message.call_args[1]["reply_markup"]
        wb.handle_callback(make_cb(rps_mk.keyboard[0][0].callback_data, 70001, "ماجد", "majed", m_rps))

        # تسبيح
        m_tsb = make_msg("تسبيح", uid=70001, chat_id=cid)
        wb.process_text_commands(m_tsb)
        tsb_cb = self.mock_tb.send_message.call_args[1]["reply_markup"].keyboard[0][0].callback_data
        wb.handle_callback(make_cb(tsb_cb, 70001, "ماجد", "majed", m_tsb))
        self.assertEqual(wb.TASBIH_COUNTS[tsb_cb.split(":")[1]], 1)

        # السورس والتأكد من حقوق المطور
        wb.process_text_commands(make_msg("السورس", uid=70001, chat_id=cid))
        src_txt = self.mock_tb.send_message.call_args[0][1]
        self.assertIn("vuyus", src_txt)
        self.assertIn("9067857838", src_txt)
        self.assertIn("TepthonArab", src_txt)
        self.assertIn("☆┊", src_txt)
        self.assertIn("-⛥⤻", src_txt)

    def test_09_new_commands_and_unified_format(self) -> None:
        cid = -1005007
        self.mock_tb.get_chat_member_count.return_value = 42
        wb.process_text_commands(make_msg("تفعيل", uid=20001, chat_id=cid))

        # 1) ملاحظات القروب (#) + معلومات القروب + المشرفين
        wb.process_text_commands(make_msg("اضف ملاحظة الدعم | تواصل مع @vuyus", uid=20002, chat_id=cid))
        wb.process_text_commands(make_msg("#الدعم", uid=80001, first_name="حمد", chat_id=cid))
        self.assertIn("@vuyus", self.mock_tb.send_message.call_args[0][1])

        wb.process_text_commands(make_msg("معلومات القروب", uid=80001, chat_id=cid))
        self.assertIn("42", self.mock_tb.send_message.call_args[0][1])

        # 2) بنك متوسع: هدية يومية، عمل، تعدين، قرض وسداد، تبرع
        wb.create_bank_account(80001, "بنك الراجحي 🏦")
        wb.process_text_commands(make_msg("هدية يومية", uid=80001, chat_id=cid))
        wb.process_text_commands(make_msg("عمل", uid=80001, chat_id=cid))
        wb.process_text_commands(make_msg("تعدين", uid=80001, chat_id=cid))
        bal_before_loan = wb.get_bank_account(80001)["balance"]
        wb.process_text_commands(make_msg("قرض 1000", uid=80001, chat_id=cid))
        self.assertEqual(wb.get_bank_account(80001)["balance"], bal_before_loan + 1000)
        self.assertEqual(wb.get_bank_account(80001)["loan_amount"], 1100)
        wb.process_text_commands(make_msg("سداد القرض", uid=80001, chat_id=cid))
        self.assertEqual(wb.get_bank_account(80001)["loan_amount"], 0)
        wb.process_text_commands(make_msg("تبرع 100", uid=80001, chat_id=cid))
        self.assertEqual(wb.get_bank_account(80001)["donated_total"], 100)

        # 3) ألعاب جديدة: أعلام، كلمات، تخمين الرقم، لو خيروك
        wb.process_text_commands(make_msg("اعلام", uid=80001, chat_id=cid))
        flag_ans = wb.ACTIVE_TRIVIA[cid]["display_answer"]
        wb.process_text_commands(make_msg(flag_ans, uid=80001, chat_id=cid))
        self.assertNotIn(cid, wb.ACTIVE_TRIVIA)

        wb.process_text_commands(make_msg("تخمين", uid=80001, chat_id=cid))
        secret_num = wb.GUESS_GAMES[cid]["target"]
        wb.process_text_commands(make_msg(str(secret_num), uid=80001, chat_id=cid))
        self.assertNotIn(cid, wb.GUESS_GAMES)

        m_wyr = make_msg("لو خيروك", uid=80001, chat_id=cid)
        wb.process_text_commands(m_wyr)
        wyr_cb = self.mock_tb.send_message.call_args[1]["reply_markup"].keyboard[0][0].callback_data
        wb.handle_callback(make_cb(wyr_cb, 80001, "حمد", "hamad", m_wyr))
        wid = wyr_cb.split(":")[1]
        self.assertIn(80001, wb.WOULD_YOU_RATHER[wid]["v1"])

        # 4) زخرفة + احسب عمري + م6 و م7 + أوامر المطور الجديدة
        wb.process_text_commands(make_msg("زخرف محمد", uid=80001, chat_id=cid))
        self.assertIn("☆┊محمد", self.mock_tb.send_message.call_args[0][1])

        wb.process_text_commands(make_msg("م6", uid=80001, chat_id=cid))
        self.assertIn("•-⛥⤻", self.mock_tb.send_message.call_args[0][1])
        wb.process_text_commands(make_msg("م7", uid=wb.DEV_ID, chat_id=cid))
        self.assertIn("اضافة رصيد", self.mock_tb.send_message.call_args[0][1])

        wb.process_text_commands(make_msg("البنج", uid=wb.DEV_ID, chat_id=wb.DEV_ID, chat_type="private"))
        wb.process_text_commands(make_msg("القروبات", uid=wb.DEV_ID, chat_id=wb.DEV_ID, chat_type="private"))
        wb.process_text_commands(make_msg("اضافة رصيد 80001 500", uid=wb.DEV_ID, chat_id=wb.DEV_ID, chat_type="private"))
        self.assertIn("ريال", self.mock_tb.send_message.call_args[0][1])


if __name__ == "__main__":
    unittest.main(verbosity=2)


