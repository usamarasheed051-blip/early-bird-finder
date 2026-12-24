const el=id=>document.getElementById(id);
const esc=value=>String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
async function load(){
  el("status").textContent="Updating product list…";
  el("refresh").disabled=true;
  try{
    const response=await fetch(API_BASE_URL+"/api/products?limit=150",{cache:"no-store"});
    const data=await response.json();
    if(!response.ok)throw new Error(data.error||"Feed unavailable");
    const products=Array.isArray(data.products)?data.products:[];
    el("count").textContent=products.length+" products";
    el("products").innerHTML=products.map(p=>{
      const url=p.url||p.product_url||"#";
      const price=p.price?("£"+esc(p.price)):"See AliExpress";
      return '<a class="product" href="'+esc(url)+'" target="_blank" rel="noopener"><img loading="lazy" src="'+esc(p.image_url||"")+'" alt=""><div class="details"><div class="title">'+esc(p.title||"AliExpress product")+'</div><div class="price">'+price+'</div><div class="tags"><span class="tag">Early Bird Deal</span><span class="tag">Choice</span><span class="tag">Free shipping £8+</span></div></div></a>';
    }).join("")||'<div class="empty">No matching products found yet. Please refresh later.</div>';
    el("status").textContent="Updated "+new Date(data.fetchedAt||Date.now()).toLocaleTimeString();
  }catch(error){el("status").textContent=error.message;el("products").innerHTML='<div class="empty">Could not load deals. Please try again.</div>'}
  finally{el("refresh").disabled=false}
}
el("refresh").addEventListener("click",load);load();