const {test,expect}=require('@playwright/test');
const {randomUUID}=require('node:crypto');
test.afterEach(async ({page},info)=>{
  if(!page.isClosed()) await page.screenshot({path:info.outputPath('evidence.png'),fullPage:true});
});
async function register(page,domain='sdu.edu.kz'){
 await page.goto('/register');
 await page.getByLabel('Full name').fill('CI Demo Researcher');
 await page.getByLabel('SDU email').fill('ci-'+randomUUID()+'@'+domain);
 await page.getByLabel('Password').fill('TestPassword123!');
 await page.getByRole('button',{name:'Sign up'}).click();
}
test('Registration with SDU email',async({page})=>{
 await register(page); await expect(page).toHaveURL(/\/interests$/);
});
test('Reject non-SDU registration',async({page})=>{
 await register(page,'example.com'); await expect(page.getByRole('alert')).toBeVisible();
});
test('Reject invalid login',async({page})=>{
 await page.goto('/login'); await page.getByLabel('Email').fill('missing@sdu.edu.kz'); await page.getByLabel('Password').fill('WrongPassword123'); await page.getByRole('button',{name:'Sign in'}).click(); await expect(page.getByRole('alert')).toBeVisible();
});
test('Protect private profile',async({page})=>{
 await page.goto('/profile'); await expect(page).toHaveURL(/\/login$/);
});
test('Select research interests',async({page})=>{
 await register(page); await expect(page).toHaveURL(/\/interests$/); await page.getByRole('button',{name:'Machine Learning',exact:true}).click(); await expect(page.getByRole('button',{name:'Machine Learning',exact:true})).toHaveAttribute('aria-pressed','true'); await page.getByRole('button',{name:/Continue/}).click(); await expect(page).toHaveURL('http://localhost:5173/');
});
test('Skip onboarding',async({page})=>{
 await register(page); await page.getByRole('button',{name:'Skip for now'}).click(); await expect(page).toHaveURL('http://localhost:5173/');
});
test('Swagger API documentation',async({page})=>{
 const assets = ['swagger-ui-bundle.js', 'swagger-ui.css'];
 await page.route('https://cdn.jsdelivr.net/npm/swagger-ui-dist@*/swagger-ui*', async route => {
   const asset = new URL(route.request().url()).pathname.split('/').pop();
   if (!assets.includes(asset)) return route.fallback();
   await route.fulfill({ path: require.resolve(`swagger-ui-dist/${asset}`) });
 });
 await page.goto('http://localhost:8000/docs'); await expect(page.locator('.swagger-ui .opblock').first()).toBeVisible();
});
