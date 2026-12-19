class SearchAgent:
    name = "Search"
    actions = {"search"}

    async def run(self, ctx, step):
        provider = ctx.provider
        if not provider:
            return await ctx.control("search", step.value)
        return await ctx.control("search:" + provider, step.value)
