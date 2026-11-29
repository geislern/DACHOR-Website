""" Tests for the helpers shared by the test suites
"""
import datetime

from django.test import SimpleTestCase

from dachor.unittest_helpers import (attribute, css_classes, find_tag_with, form_fields,
                                     frozen_now, has_flag, news_entry, TODAY)


class HelperTests(SimpleTestCase):
    """ Test the markup helpers, whose mistakes would make other tests pass or fail wrongly
    """

    def test_attribute_reads_only_the_named_attribute(self):
        """ An attribute is found in either quoting, but not as part of another name
        """
        cases = [
            ('<a href="/x" class="nav">', 'href', '/x'),
            ("<a class='nav link'>", 'class', 'nav link'),
            ('<a data-name="no" name="yes">', 'name', 'yes'),
            ('<meta content="name=no" name="yes">', 'name', 'yes'),
            # Quoted text inside another value is no attribute
            ('<meta content="a name=\'no\'" name="yes">', 'name', 'yes'),
            ('<meta content=\'name="no"\'>', 'name', None),
            ('<a title="a > b" href="/x">', 'href', '/x'),
            ('<a HREF="/x">', 'href', '/x'),
            ('<input value="">', 'value', ''),
            ('<input disabled>', 'disabled', None),
            # Only the opening tag counts, not the elements inside it
            ('<form action="/a"><input name="x"></form>', 'name', None),
            ('<a data-name="no">', 'name', None),
            ('<option value=T>', 'value', None),
        ]
        for tag, name, expected in cases:
            with self.subTest(tag=tag, name=name):
                self.assertEqual(attribute(tag, name), expected)

    def test_has_flag_ignores_attribute_values(self):
        """ A boolean attribute counts only as an attribute, not inside another one's value
        """
        cases = [
            ('<option value="T" selected>', True),
            ('<option selected="selected" value="T">', True),
            ('<option class="selected" value="T">', False),
            ("<option title='not selected'>", False),
            ('<option data-unselected>', False),
            ('<option title="a > b" selected>', True),
            ('<option title=\'x selected\' value="T">', False),
            ('<option value="T" selected/>', True),
        ]
        for tag, expected in cases:
            with self.subTest(tag=tag):
                self.assertIs(has_flag(tag, 'selected'), expected)

    def test_find_tag_with_ignores_order_and_quoting(self):
        """ The first tag of the given name with all given values is returned
        """
        html = ('<link rel="stylesheet" href="/a.css"><meta name="robots">'
                "<meta content='Text' name='description'><meta name=\"description\">")
        self.assertEqual(find_tag_with(html, 'meta', name='description'),
                         "<meta content='Text' name='description'>")
        self.assertIsNone(find_tag_with(html, 'meta', name='keywords'))
        self.assertIsNone(find_tag_with(html, 'link', rel='canonical'))
        # <li> must not match <link>
        self.assertIsNone(find_tag_with(html, 'li'))
        # A > inside a value does not end the tag early
        self.assertEqual(find_tag_with('<a title="a > b" href="/x">', 'a', href='/x'),
                         '<a title="a > b" href="/x">')

    def test_css_classes_collects_every_class(self):
        """ Classes are collected from every tag in either quoting, but not from data-class
        """
        html = ('<div class="row  g-2"><span class=\'badge\'></span>'
                '<p data-class="ignored"></p><a title="class=\'ignored\'" class="nav">'
                '<b title="a > b" class="bold"></b></div>')
        self.assertEqual(css_classes(html), {'row', 'g-2', 'badge', 'nav', 'bold'})

    def test_form_fields_submits_like_a_browser(self):
        """ Inputs without a value are submitted as a browser would, never as None
        """
        form = ('<form><input name="text"><input type="checkbox" name="box" checked>'
                '<input type="checkbox" name="off"><input type="radio" name="r" value="a">'
                '<input type="hidden" name="token" value="abc"><input value="unnamed"></form>')
        self.assertEqual(form_fields(form), {'text': '', 'box': 'on', 'token': 'abc'})

    def test_form_fields_skips_what_a_browser_does_not_submit(self):
        """ Disabled inputs and buttons are left out, but a value merely saying so is not
        """
        form = ('<form><input name="off" value="1" disabled>'
                '<input type="checkbox" name="box" checked disabled="disabled">'
                '<input type="submit" name="go" value="Go"><input type="reset" name="r">'
                '<input type="button" name="b" value="B"><input type="image" name="i">'
                '<input type="file" name="f">'
                '<input name="kept" value="disabled" title="type=\'submit\'"></form>')
        self.assertEqual(form_fields(form), {'kept': 'disabled'})

    def test_news_entry_returns_the_whole_entry(self):
        """ The innermost entry holding the title is returned, from <li> to its </li>

        The tests use the entry for checks that something is absent, which a
        shortened entry would pass without checking anything.
        """
        cases = [
            ('plain', '<ul><li><a>Konzert</a> 19:30 Uhr</li><li>Other</li></ul>',
             '<li><a>Konzert</a> 19:30 Uhr</li>'),
            ('nested list after the title',
             '<ul><li>Konzert<ul><li>Detail</li></ul> 19:30 Uhr</li></ul>',
             '<li>Konzert<ul><li>Detail</li></ul> 19:30 Uhr</li>'),
            ('innermost of nested entries',
             '<ul><li>Outer<ul><li>Konzert</li></ul> tail</li></ul>', '<li>Konzert</li>'),
            ('closed entry before it', '<li>Konzert am Abend</li><li> Konzert </li>',
             '<li> Konzert </li>'),
            ('head links are no entries',
             '<link rel="icon" href="/f"><p>Konzert</p><ul><li><b>Konzert</b></li></ul>',
             '<li><b>Konzert</b></li>'),
        ]
        for case, html, expected in cases:
            with self.subTest(case=case):
                self.assertEqual(news_entry(html, 'Konzert'), expected)

    def test_news_entry_matches_the_whole_escaped_title(self):
        """ The title is matched escaped and in full, never as part of a longer text
        """
        self.assertEqual(news_entry('<li>Konzert &amp; Party</li>', 'Konzert & Party'),
                         '<li>Konzert &amp; Party</li>')
        self.assertIsNone(news_entry('<li>Sommerkonzert</li>', 'Konzert'))
        self.assertIsNone(news_entry('<li>Das Konzert fällt aus</li>', 'Konzert'))

    def test_news_entry_not_found(self):
        """ None is returned for a title outside any entry or in an unclosed entry
        """
        self.assertIsNone(news_entry('<p>Konzert</p>', 'Konzert'))
        self.assertIsNone(news_entry('<li>Konzert<li>Next</li>', 'Konzert'))


class FreezeTests(SimpleTestCase):
    """ Test the moment the tests treat as now
    """

    def test_frozen_now_is_the_day_before_in_utc(self):
        """ The moment lies on the given day locally, but still on the day before in UTC
        """
        now = frozen_now()
        self.assertEqual(now.date(), TODAY - datetime.timedelta(days=1))

    def test_frozen_now_refuses_a_future_day(self):
        """ A day in the future would log out clients that logged in before freezing
        """
        with self.assertRaisesRegex(AssertionError, "clock"):
            frozen_now(datetime.date.today() + datetime.timedelta(days=2))
