RULE_GUIDANCE = {
    "image-alt": ("Image needs a description", "Some pictures have no text description. A screen reader cannot tell someone what the picture shows.", "Add a short alt description to meaningful images. Use empty alt text for decorative images."),
    "label": ("Form field needs a label", "A text box does not have a clear name, so someone using a screen reader may not know what to type.", "Add a visible label such as 'Search' and connect it to the text box."),
    "select-name": ("Dropdown needs a label", "The dropdown does not say what choice it is asking for.", "Add a visible label and connect it to the dropdown."),
    "button-name": ("Button needs a name", "The button has no readable name, so assistive technology may not explain what it does.", "Add visible button text or a short accessible label such as 'Settings'."),
    "link-name": ("Link needs a name", "The link has no readable name, so assistive technology may not explain where it goes.", "Give the link visible text or an accessible label that describes its destination."),
    "aria-roles": ("Page control has an invalid role", "A page element uses an invalid accessibility instruction, so assistive technology may describe it incorrectly.", "Use a standard HTML control where possible, or replace the role with a valid role for that element."),
    "heading-order": ("Headings skip a level", "The page jumps over a heading level. This can make the page harder to follow with a screen reader.", "Keep headings in order, for example: main heading, section heading, then subsection heading."),
    "color-contrast": ("Text is hard to read", "Some text may blend into its background, which makes it harder to read.", "Use darker text or a lighter background so the text stands out more."),
    "region": ("Page content needs clearer sections", "Some content is outside a named page section, making it harder to jump around with assistive technology.", "Put the content inside a suitable main, navigation, or other named page section."),
    "page-has-heading-one": ("Page needs a main heading", "The page has no main heading to tell people what the page is about.", "Add one clear main heading near the top of the page."),
    "html-has-lang": ("Page needs a language setting", "The page does not tell assistive technology which language to use.", "Set the page language on the opening html tag, for example lang='en'."),
    "landmark-one-main": ("Page needs a main content section", "The page does not clearly mark its main content area.", "Wrap the main page content in one main element."),
}


def _rule(bug) -> str | None:
    logs = bug.logs or []
    return logs[0].get("rule") if logs and isinstance(logs[0], dict) else None


def beginner_details(bug) -> dict[str, str]:
    rule = _rule(bug)
    if rule in RULE_GUIDANCE:
        title, explanation, fix = RULE_GUIDANCE[rule]
    elif bug.title.startswith("Failed network request"):
        title = "A page resource did not load"
        explanation = "The browser could not load one of the page's files. Some page content or behavior may be affected."
        fix = "Open the page in a normal browser and check whether anything is missing. A blocked analytics request can usually be ignored."
    elif "http " in bug.title.lower():
        title = "A page request returned an error"
        explanation = "The website or one of its files returned an error instead of loading normally."
        fix = "Open the page again and check the failing address. If it is part of the site, ask a developer to fix that request."
    elif "console error" in bug.title.lower():
        title = "The page reported a browser error"
        explanation = "The page reported an error while Scout was using it. Some behavior may not work as expected."
        fix = "Ask a developer to check the browser console for this page and confirm whether the error affects visitors."
    elif "did not respond" in bug.title.lower():
        title = "A control did not respond"
        explanation = "Scout could not complete an interaction with this control. It may be unavailable or behaving unexpectedly."
        fix = "Try the control manually. If it also fails for you, ask a developer to check it."
    else:
        title = bug.title.removeprefix("Accessibility: ")
        explanation = bug.description or "Scout noticed something unexpected while checking this page."
        fix = "Open the screenshot and page, then ask a developer to confirm the behavior and decide on a fix."
    priority = {"critical": "Fix soon", "high": "Important", "medium": "Review", "low": "Minor"}.get(bug.severity, "Review")
    if bug.confidence == "potential":
        priority += " - please confirm"
    return {"title": title, "explanation": explanation, "fix": fix, "priority": priority}
