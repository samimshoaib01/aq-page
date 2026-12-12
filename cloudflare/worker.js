export default {
  fetch(request) {
    const target = new URL(request.url);
    if (target.hostname !== "aq.shoaib.com.np") {
      return new Response("Not found", { status: 404 });
    }
    if (target.protocol === "http:") {
      target.protocol = "https:";
      return Response.redirect(target.href, 308);
    }
    target.hostname = "aq-overlay.onrender.com";
    return fetch(new Request(target.href, request), { redirect: "manual" });
  },
};
