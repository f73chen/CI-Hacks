// Only for the one-container deploy (the repo's Dockerfile), where PLAN_SERVER is set at build time:
// /plan/* is passed to glycoguard-issue-pack/server.py running beside this app, so /doctor can show
// its doctor view from the same address. Without PLAN_SERVER nothing changes.
const planServer = process.env.PLAN_SERVER;

export default {
  async rewrites() {
    return { beforeFiles: planServer ? [{ source: "/plan/:path*", destination: `${planServer}/:path*` }] : [] };
  }
};
