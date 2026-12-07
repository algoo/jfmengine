import importlib
import re
from textwrap import dedent

from django.conf import settings
from django.contrib.staticfiles.storage import staticfiles_storage
from django.core.management.base import BaseCommand
from django.templatetags.static import static
from django.urls import reverse
from django_jinja_markdown.extensions import MarkdownExtension
from django_jinja_markdown.templatetags.md import markdown
from jinja2 import Environment
from jinja2 import nodes
from jinja2.ext import Extension

from jssg.templatetags.filter_opengraph_metadata import filter_opengraph_metadata
from jssg.templatetags.functions_url import url_for_slug, url_for_slug_path


class SpacelessExtension(Extension):
    tags = {"spaceless"}

    def parse(self, parser):
        lineno = next(parser.stream).lineno
        body = parser.parse_statements(["name:endspaceless"], drop_needle=True)
        return nodes.CallBlock(
            self.call_method("_strip_spaces", []),
            [],
            [],
            body,
        ).set_lineno(lineno)

    def _strip_spaces(self, caller):
        return re.sub(r">\s+<", "><", caller())

class JFMEMarkdownExtension(MarkdownExtension):
    def _markdown_support(self, caller):
        """
        Parse template with markdown.

        :param caller:  - caller of method;
        :return:        - parsed template.
        """
        return self.environment.markdowner.convert(dedent(caller())).strip()


def static_with_hash(path):
    """
    Get the URL for a static file using the manifest hash
    This is the equivalent of static for django templates except that it is ready
    to use in jinja. The default static function of jinja2 does not compute hashed name
    """
    # In development, skip hashing for live reloading
    if settings.DEBUG:
        return staticfiles_storage.url(path)

    if hasattr(staticfiles_storage, "stored_name"):
        try:
            hashed_name = staticfiles_storage.stored_name(path)
            return staticfiles_storage.url(hashed_name)
        except ValueError as e:
            print(e)
            # File not in manifest, return unhashed URL
            return staticfiles_storage.url(path)
    else:
        # Non-manifest storage (dev mode), just return the URL
        return staticfiles_storage.url(path)


def environment(**options):
    env = Environment(**options)
    env.globals.update(
        {
            "static": static_with_hash,  # instead of staticfiles_storage.url or even static
            "url": reverse,
            "url_for": reverse,  # added for ease of use only (same naming as in django templates)
            "markdown": markdown,
            "url_for_slug": url_for_slug,
            "url_for_slug_path": url_for_slug_path,
        }
    )
    env.filters.update({"filter_opengraph_metadata": filter_opengraph_metadata})

    # HACK - 2024-08-28 - D.A. - We remove the "nl" extension because
    # it inserts <br/> tags on every end of line.
    env.markdowner.inlinePatterns.deregister("nl")

    for templatetag in settings.JFME_ADDITIONAL_JINJA2_FUNCTIONS:
        module_name, function_name = settings.JFME_ADDITIONAL_JINJA2_FUNCTIONS[
            templatetag
        ].rsplit(".", 1)
        try:
            module = importlib.import_module(module_name)
            function = getattr(module, function_name)
        except Exception:
            command = BaseCommand()
            command.stdout.write(
                command.style.ERROR(
                    "Error: JFME_ADDITIONAL_JINJA2_FUNCTIONS: couldn't import '"
                    + settings.JFME_ADDITIONAL_JINJA2_FUNCTIONS[templatetag]
                    + "'"
                )
            )
        else:
            if templatetag not in env.globals:
                env.globals.update({templatetag: function})
            else:
                command = BaseCommand()
                command.stdout.write(
                    command.style.ERROR(
                        "Error: JFME_ADDITIONAL_JINJA2_FUNCTIONS: '"
                        + templatetag
                        + "' function already exists"
                    )
                )

    for templatetag in settings.JFME_ADDITIONAL_JINJA2_FILTERS:
        module_name, function_name = settings.JFME_ADDITIONAL_JINJA2_FILTERS[
            templatetag
        ].rsplit(".", 1)
        try:
            module = importlib.import_module(module_name)
            function = getattr(module, function_name)
        except Exception:
            command = BaseCommand()
            command.stdout.write(
                command.style.ERROR(
                    "Error: JFME_ADDITIONAL_JINJA2_FILTERS: couldn't import '"
                    + settings.JFME_ADDITIONAL_JINJA2_FILTERS[templatetag]
                    + "'"
                )
            )
        else:
            if templatetag not in env.filters:
                env.filters.update({templatetag: function})
            else:
                command = BaseCommand()
                command.stdout.write(
                    command.style.ERROR(
                        "Error: JFME_ADDITIONAL_JINJA2_FILTERS: '"
                        + templatetag
                        + "' filter already exists"
                    )
                )

    return env
