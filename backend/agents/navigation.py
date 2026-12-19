from backend.skills.sites import destination


class NavigationAgent:
    name = "Navigation"
    actions = {"open", "chrome", "new tab", "new window", "switch", "close",
               "close tab", "close all tabs", "list tabs", "next tab", "previous tab", "reopen tab", "back",
               "forward", "reload", "history", "downloads", "bookmark"}

    async def run(self, ctx, step):
        if step.action == "open":
            destination(step.value)
        return await ctx.control(step.action, step.value)
