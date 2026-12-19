using Godot;
using System;
using System.Collections.Generic;

// An intentionally compact, single-player prototype. All models are made at runtime.
public partial class Game : Node3D
{
    private CharacterBody3D player = null!;
    private Camera3D camera = null!;
    private Label hud = null!, message = null!, crosshair = null!;
    private Node3D? baseNode;
    private Node3D heldModel = null!;
    // World coordinates remain in doubles; visible geometry is kept near the origin.
    private const double WorldWidth = 4_000_000, WorldHeight = 3_200_000;
    private const int ChunkSize = 400, TileSize = 50;
    private double originX, originZ;
    private readonly Dictionary<(long, long), Node3D> chunks = new();
    private Node3D terrainRoot = null!;
    private MeshInstance3D ground = null!;
    private FastNoiseLite terrainNoise = null!;
    private PanelContainer mapPanel = null!;
    private TextureRect mapImage = null!;
    private Control mapMarker = null!;
    private Label mapCoordinates = null!;
    private bool mapOpen;
    private PanelContainer inventoryPanel = null!;
    private GridContainer inventoryGrid = null!;
    private bool inventoryOpen;
    private string equipped = "камень";
    private readonly Dictionary<string, Texture2D> icons = new();
    private readonly Random random = new(42);
    private readonly List<Creature> creatures = new();
    private readonly Dictionary<string, int> bag = new() { ["wood"] = 0, ["stone"] = 0, ["cloth"] = 0 };
    private int health = 100, food = 100, woodInCupboard, stoneInCupboard, baseHealth = 100, bench;
    private bool axe, pickaxe, spear, stoneBase;
    private double upkeepTimer, hungerTimer, messageTimer, hitCooldown;
    private float pitch;

    public override void _Ready()
    {
        MakeWorld();
        MakePlayer();
        UpdateChunks();
        for (int i = 0; i < 5; i++) SpawnCreature(RandomPosition(15, 38));
        MakeUi();
        Equip("камень");
        Input.MouseMode = Input.MouseModeEnum.Captured;
        Say("Добро пожаловать! Бейте деревья и камни левой кнопкой мыши.", 7);
    }

    private static StandardMaterial3D Material(Color color) => new() { AlbedoColor = color, Roughness = 1f };
    private MeshInstance3D Box(Node3D parent, Vector3 position, Vector3 size, Color color, bool collision = false)
    {
        var node = new MeshInstance3D { Mesh = new BoxMesh { Size = size }, Position = position, MaterialOverride = Material(color) };
        parent.AddChild(node);
        if (collision)
        {
            var body = new StaticBody3D();
            node.AddChild(body);
            body.AddChild(new CollisionShape3D { Shape = new BoxShape3D { Size = size } });
        }
        return node;
    }
    private MeshInstance3D Sphere(Node3D parent, Vector3 position, float radius, Color color)
    {
        var node = new MeshInstance3D { Mesh = new SphereMesh { Radius = radius, Height = radius * 2 }, Position = position, MaterialOverride = Material(color) };
        parent.AddChild(node);
        return node;
    }
    private void MakeWorld()
    {
        var environment = new WorldEnvironment();
        environment.Environment = new Godot.Environment { BackgroundMode = Godot.Environment.BGMode.Color, BackgroundColor = new Color("87b8ce"), AmbientLightSource = Godot.Environment.AmbientSource.Color, AmbientLightColor = Colors.White, AmbientLightEnergy = 0.7f };
        AddChild(environment);
        AddChild(new DirectionalLight3D { RotationDegrees = new Vector3(-55, -30, 0), LightEnergy = 1.1f });
        terrainNoise = new FastNoiseLite { Seed = 173, Frequency = .000035f };
        terrainRoot = new Node3D(); AddChild(terrainRoot);
        ground = Box(this, new Vector3(0, -.6f, 0), new Vector3(5000, 1, 5000), new Color("66834b"), true);
        // The collider is invisible; streamed surface tiles provide the visible colors.
        ground.Visible = false;
    }
    // Island proportions and color bands are inspired by the reference, not an exact copy.
    private float LandValue(double x, double z)
    {
        double nx = x / (WorldWidth / 2), nz = z / (WorldHeight / 2);
        double ell = 1 - Math.Pow(Math.Abs(nx), 2.5) - Math.Pow(Math.Abs(nz), 2.7);
        float noise = terrainNoise.GetNoise2D((float)x, (float)z);
        double coast = ell + noise * .20;
        // Two winding channels, bounded to the southern interior.
        if (nz > .03 && nz < .88 && Math.Abs(nx - .30 * Math.Sin(nz * 5.5) + .05) < .018) coast = -0.12;
        return (float)coast;
    }
    private Color WorldColor(double x, double z)
    {
        float land = LandValue(x, z);
        if (land < 0) return new Color("275b68");
        if (land < .045f) return new Color("b4a77c");
        double north = z / (WorldHeight / 2);
        float noise = terrainNoise.GetNoise2D((float)x + 70000, (float)z - 40000);
        if (north < -.40 + noise * .12) return new Color("d9e1df");
        if (north > .43 + noise * .08) return new Color("b1a982");
        return noise > .15f ? new Color("718449") : new Color("607743");
    }
    private void UpdateChunks()
    {
        double wx = originX + player.Position.X, wz = originZ + player.Position.Z;
        long cx = (long)Math.Floor(wx / ChunkSize), cz = (long)Math.Floor(wz / ChunkSize);
        var remove = new List<(long, long)>();
        foreach (var pair in chunks) if (Math.Abs(pair.Key.Item1 - cx) > 1 || Math.Abs(pair.Key.Item2 - cz) > 1) { pair.Value.QueueFree(); remove.Add(pair.Key); }
        foreach (var key in remove) chunks.Remove(key);
        for (long x = cx - 1; x <= cx + 1; x++) for (long z = cz - 1; z <= cz + 1; z++)
            if (!chunks.ContainsKey((x, z))) CreateChunk(x, z);
    }
    private void CreateChunk(long cx, long cz)
    {
        var chunk = new Node3D { Position = new Vector3((float)(cx * ChunkSize - originX), 0, (float)(cz * ChunkSize - originZ)) };
        terrainRoot.AddChild(chunk); chunks[(cx, cz)] = chunk;
        for (int x = 0; x < ChunkSize / TileSize; x++) for (int z = 0; z < ChunkSize / TileSize; z++)
        {
            double wx = cx * ChunkSize + x * TileSize + TileSize / 2.0, wz = cz * ChunkSize + z * TileSize + TileSize / 2.0;
            Box(chunk, new Vector3(x * TileSize + TileSize / 2f, -.04f, z * TileSize + TileSize / 2f), new Vector3(TileSize, .08f, TileSize), WorldColor(wx, wz));
        }
        var rnd = new Random(unchecked((int)(cx * 73856093 ^ cz * 19349663 ^ 173)));
        for (int i = 0; i < 30; i++)
        {
            float x = (float)rnd.NextDouble() * ChunkSize, z = (float)rnd.NextDouble() * ChunkSize;
            double wx = cx * ChunkSize + x, wz = cz * ChunkSize + z;
            if (LandValue(wx, wz) < .03f || (wx * wx + wz * wz < 65)) continue;
            int type = rnd.Next(3);
            var resource = new ResourceNode(type == 0 ? "дерево" : type == 1 ? "камень" : "ткань", type == 2 ? 1 : 5, new Vector3(x, 0, z));
            chunk.AddChild(resource);
            if (type == 0)
            {
                Box(resource, new Vector3(0, 1.5f, 0), new Vector3(.7f, 3, .7f), new Color("715039"));
                Sphere(resource, new Vector3(0, 3.6f, 0), 1.7f, new Color("365d32"));
                AddCollider(resource, new BoxShape3D { Size = new Vector3(1.1f, 3.4f, 1.1f) }, new Vector3(0, 1.7f, 0));
            }
            else if (type == 1)
            {
                var model = Sphere(resource, new Vector3(0, .55f, 0), .8f, new Color("8c908b")); model.Scale = new Vector3(1.2f, .7f, 1);
                AddCollider(resource, new SphereShape3D { Radius = .8f }, new Vector3(0, .55f, 0));
            }
            else
            {
                Box(resource, new Vector3(0, .35f, 0), new Vector3(.5f, .7f, .5f), new Color("7ca641"));
                AddCollider(resource, new BoxShape3D { Size = new Vector3(.8f, 1, .8f) }, new Vector3(0, .5f, 0));
            }
        }
    }
    private void RebaseWorld()
    {
        if (Math.Abs(player.Position.X) < 1000 && Math.Abs(player.Position.Z) < 1000) return;
        var shift = new Vector3(Mathf.Round(player.Position.X / ChunkSize) * ChunkSize, 0, Mathf.Round(player.Position.Z / ChunkSize) * ChunkSize);
        originX += shift.X; originZ += shift.Z;
        player.Position -= shift;
        foreach (var chunk in chunks.Values) chunk.Position -= shift;
        if (baseNode != null) baseNode.Position -= shift;
        foreach (var creature in creatures) creature.Position -= shift;
        ground.Position = new Vector3(player.Position.X, -.6f, player.Position.Z);
    }
    private Vector3 RandomPosition(float minDistance, float maxDistance)
    {
        double angle = random.NextDouble() * Math.Tau;
        float distance = minDistance + (float)random.NextDouble() * (maxDistance - minDistance);
        return new Vector3(Mathf.Cos((float)angle) * distance, 0, Mathf.Sin((float)angle) * distance);
    }
    private static void AddCollider(Node3D node, Shape3D shape, Vector3 offset)
    {
        var body = new StaticBody3D();
        node.AddChild(body);
        body.AddChild(new CollisionShape3D { Shape = shape, Position = offset });
    }
    private void MakePlayer()
    {
        player = new CharacterBody3D { Position = new Vector3(0, 1.1f, 0) };
        AddChild(player);
        player.AddChild(new CollisionShape3D { Shape = new CapsuleShape3D { Radius = .35f, Height = 1.8f } });
        camera = new Camera3D { Position = new Vector3(0, .65f, 0), Current = true };
        player.AddChild(camera);
        heldModel = new Node3D { Position = new Vector3(.42f, -.38f, -.75f), RotationDegrees = new Vector3(0, 0, -20) };
        camera.AddChild(heldModel);
    }
    private void MakeUi()
    {
        var canvas = new CanvasLayer(); AddChild(canvas);
        hud = new Label { Position = new Vector2(18, 15) };
        hud.AddThemeFontSizeOverride("font_size", 18); canvas.AddChild(hud);
        message = new Label { Position = new Vector2(18, 275) };
        message.AddThemeFontSizeOverride("font_size", 20); canvas.AddChild(message);
        crosshair = new Label { Text = "+", HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center, MouseFilter = Control.MouseFilterEnum.Ignore };
        crosshair.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.Center);
        crosshair.Position = new Vector2(-10, -20);
        crosshair.AddThemeFontSizeOverride("font_size", 28); canvas.AddChild(crosshair);
        var controls = new Label { Text = "WASD — движение  |  пробел — прыжок  |  ЛКМ — добыча / атака  |  Tab — инвентарь  |  G — карта  |  Esc — курсор\n1 — топор   2 — кирка   3 — копьё   4 — верстак   5 — база   6 — улучшить базу\n7 — шкаф   8 — поесть (ткань)   Q — камень   R — вернуться к базе" };
        controls.SetAnchorsAndOffsetsPreset(Control.LayoutPreset.BottomLeft);
        controls.Position = new Vector2(18, -95);
        controls.AddThemeFontSizeOverride("font_size", 16); canvas.AddChild(controls);
        MakeInventory(canvas);
        MakeMap(canvas);
        RefreshHud();
    }
    private void MakeInventory(CanvasLayer canvas)
    {
        inventoryPanel = new PanelContainer { Visible = false };
        inventoryPanel.SetAnchorsPreset(Control.LayoutPreset.Center);
        inventoryPanel.OffsetLeft = -350; inventoryPanel.OffsetTop = -235;
        inventoryPanel.OffsetRight = 350; inventoryPanel.OffsetBottom = 235;
        var background = new StyleBoxFlat { BgColor = new Color(.08f, .1f, .09f, .96f), BorderColor = new Color(.43f, .47f, .34f), BorderWidthLeft = 2, BorderWidthRight = 2, BorderWidthTop = 2, BorderWidthBottom = 2, ContentMarginLeft = 20, ContentMarginRight = 20, ContentMarginTop = 15, ContentMarginBottom = 15 };
        inventoryPanel.AddThemeStyleboxOverride("panel", background);
        canvas.AddChild(inventoryPanel);
        var column = new VBoxContainer(); inventoryPanel.AddChild(column);
        var title = new Label { Text = "ИНВЕНТАРЬ", HorizontalAlignment = HorizontalAlignment.Center };
        title.AddThemeFontSizeOverride("font_size", 28); column.AddChild(title);
        column.AddChild(new Label { Text = "Щёлкните по инструменту, чтобы взять его в руки. Tab или Esc — закрыть." });
        inventoryGrid = new GridContainer { Columns = 4, SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        inventoryGrid.AddThemeConstantOverride("h_separation", 10);
        inventoryGrid.AddThemeConstantOverride("v_separation", 10);
        column.AddChild(inventoryGrid);
        column.AddChild(new Label { Text = "Инвентарь не останавливает игру. При гибели ресурсы теряются." });
        foreach (var item in new[] { "камень-инструмент", "топор", "кирка", "копьё", "дерево", "камень", "ткань" }) icons[item] = CreateIcon(item);
    }
    private void SetInventory(bool open)
    {
        inventoryOpen = open;
        inventoryPanel.Visible = open;
        Input.MouseMode = open ? Input.MouseModeEnum.Visible : Input.MouseModeEnum.Captured;
        if (open) RefreshInventory();
    }
    private void RefreshInventory()
    {
        foreach (Node node in inventoryGrid.GetChildren()) { inventoryGrid.RemoveChild(node); node.QueueFree(); }
        AddSlot("камень-инструмент", "Камень", "камень", true, "");
        AddSlot("топор", "Топор", "топор", axe, "");
        AddSlot("кирка", "Кирка", "кирка", pickaxe, "");
        AddSlot("копьё", "Копьё", "копьё", spear, "");
        AddSlot("дерево", "Дерево", "", true, bag["wood"].ToString());
        AddSlot("камень", "Камень", "", true, bag["stone"].ToString());
        AddSlot("ткань", "Ткань", "", true, bag["cloth"].ToString());
    }
    private void AddSlot(string icon, string title, string tool, bool unlocked, string count)
    {
        var button = new Button { CustomMinimumSize = new Vector2(145, 140), Text = title + (unlocked ? (count == "" ? "" : $"  ×{count}") : "\nне создано") + (tool != "" && equipped == tool && unlocked ? "\nВ РУКАХ" : ""), Icon = icons[icon], ExpandIcon = true, IconAlignment = HorizontalAlignment.Center, VerticalIconAlignment = VerticalAlignment.Top, Disabled = !unlocked || tool == "", FocusMode = Control.FocusModeEnum.None };
        if (tool != "" && unlocked) button.Pressed += () => { Equip(tool); RefreshInventory(); };
        inventoryGrid.AddChild(button);
    }
    // Small original pixel-art icons, generated in memory; no external assets are used.
    private static Texture2D CreateIcon(string name)
    {
        var image = Image.CreateEmpty(64, 64, false, Image.Format.Rgba8);
        image.Fill(new Color(0, 0, 0, 0));
        void Dot(int x, int y, Color color, int radius = 1)
        {
            for (int dx = -radius; dx <= radius; dx++) for (int dy = -radius; dy <= radius; dy++)
                if (x + dx >= 0 && x + dx < 64 && y + dy >= 0 && y + dy < 64) image.SetPixel(x + dx, y + dy, color);
        }
        void Line(int x1, int y1, int x2, int y2, Color color, int width)
        {
            int n = Math.Max(Math.Abs(x2 - x1), Math.Abs(y2 - y1));
            for (int i = 0; i <= n; i++) { float t = n == 0 ? 0 : (float)i / n; Dot((int)Mathf.Lerp(x1, x2, t), (int)Mathf.Lerp(y1, y2, t), color, width); }
        }
        Color wood = new("90663f"), stone = new("a9aaa0"), dark = new("62533f"), cloth = new("c3bd8d");
        if (name == "топор" || name == "кирка" || name == "копьё")
        {
            Line(18, 53, 43, 13, wood, 3);
            if (name == "топор") { Line(31, 21, 49, 31, stone, 5); Line(31, 21, 30, 30, stone, 3); }
            if (name == "кирка") { Line(27, 16, 50, 29, stone, 3); Line(24, 20, 27, 16, stone, 2); }
            if (name == "копьё") Line(43, 13, 51, 4, stone, 3);
            Line(34, 26, 41, 30, cloth, 1);
        }
        else if (name == "дерево") { Line(15, 49, 48, 15, wood, 7); Line(18, 48, 49, 17, dark, 1); }
        else if (name == "ткань") { for (int y = 15; y < 50; y++) for (int x = 13; x < 52; x++) Dot(x, y, (x + y) % 7 == 0 ? dark : cloth, 0); }
        else { for (int y = 12; y < 52; y++) for (int x = 10; x < 54; x++) if ((x-32)*(x-32)*4 + (y-32)*(y-32)*5 < 1800) Dot(x, y, (x * 7 + y * 13) % 11 < 3 ? dark : stone, 0); }
        return ImageTexture.CreateFromImage(image);
    }
    private void Equip(string item)
    {
        equipped = item;
        foreach (Node child in heldModel.GetChildren()) { heldModel.RemoveChild(child); child.QueueFree(); }
        // Low-poly models with layered materials suggest wood grain, stone and cloth bindings.
        if (item == "камень")
        {
            var rock = Sphere(heldModel, Vector3.Zero, .18f, new Color("8d8b7d"));
            rock.Scale = new Vector3(1.25f, .75f, .9f);
            Box(heldModel, new Vector3(.03f, .1f, -.12f), new Vector3(.12f, .025f, .04f), new Color("b5b4a6"));
        }
        else
        {
            float length = item == "копьё" ? .9f : .55f;
            Box(heldModel, Vector3.Zero, new Vector3(.055f, length, .055f), new Color("825633"));
            Box(heldModel, new Vector3(.03f, 0, -.03f), new Vector3(.01f, length * .8f, .01f), new Color("b18b59"));
            if (item == "топор") Box(heldModel, new Vector3(.07f, .23f, 0), new Vector3(.26f, .16f, .09f), new Color("a1a19a"));
            if (item == "кирка") Box(heldModel, new Vector3(0, .25f, 0), new Vector3(.38f, .07f, .08f), new Color("aaa9a1"));
            if (item == "копьё") { var tip = Sphere(heldModel, new Vector3(0, .49f, 0), .09f, new Color("aaa9a1")); tip.Scale = new Vector3(.55f, 1.8f, .4f); }
            Box(heldModel, new Vector3(0, item == "копьё" ? .36f : .19f, -.035f), new Vector3(.075f, .06f, .02f), new Color("c5b99b"));
        }
        if (hud != null) RefreshHud();
    }
    private void MakeMap(CanvasLayer canvas)
    {
        mapPanel = new PanelContainer { Visible = false };
        mapPanel.SetAnchorsPreset(Control.LayoutPreset.Center);
        mapPanel.OffsetLeft = -410; mapPanel.OffsetTop = -330; mapPanel.OffsetRight = 410; mapPanel.OffsetBottom = 330;
        var style = new StyleBoxFlat { BgColor = new Color(.05f, .09f, .09f, .97f), ContentMarginLeft = 15, ContentMarginRight = 15, ContentMarginTop = 10, ContentMarginBottom = 10 };
        mapPanel.AddThemeStyleboxOverride("panel", style); canvas.AddChild(mapPanel);
        var layout = new VBoxContainer(); mapPanel.AddChild(layout);
        var title = new Label { Text = "КАРТА ОСТРОВА    •    G / ESC — ЗАКРЫТЬ", HorizontalAlignment = HorizontalAlignment.Center };
        title.AddThemeFontSizeOverride("font_size", 22); layout.AddChild(title);
        var view = new Control { CustomMinimumSize = new Vector2(640, 512), SizeFlagsHorizontal = Control.SizeFlags.ShrinkCenter };
        layout.AddChild(view);
        var image = Image.CreateEmpty(512, 400, false, Image.Format.Rgba8);
        for (int y = 0; y < 400; y++) for (int x = 0; x < 512; x++)
        {
            double wx = (x / 511.0 - .5) * WorldWidth, wz = (y / 399.0 - .5) * WorldHeight;
            image.SetPixel(x, y, WorldColor(wx, wz));
        }
        mapImage = new TextureRect { Texture = ImageTexture.CreateFromImage(image), Size = new Vector2(640, 512), ExpandMode = TextureRect.ExpandModeEnum.IgnoreSize, StretchMode = TextureRect.StretchModeEnum.Scale, MouseFilter = Control.MouseFilterEnum.Ignore };
        view.AddChild(mapImage);
        mapMarker = new ColorRect { Color = new Color("ed493f"), Size = new Vector2(10, 10), MouseFilter = Control.MouseFilterEnum.Ignore };
        view.AddChild(mapMarker);
        mapCoordinates = new Label { HorizontalAlignment = HorizontalAlignment.Center };
        layout.AddChild(mapCoordinates);
        layout.AddChild(new Label { Text = "Габариты: 4000 × 3200 км • красная точка — игрок • север сверху", HorizontalAlignment = HorizontalAlignment.Center });
    }
    private void SetMap(bool open)
    {
        mapOpen = open; mapPanel.Visible = open;
        Input.MouseMode = open ? Input.MouseModeEnum.Visible : Input.MouseModeEnum.Captured;
        if (open) UpdateMapMarker();
    }
    private void UpdateMapMarker()
    {
        double x = originX + player.Position.X, z = originZ + player.Position.Z;
        mapMarker.Position = new Vector2((float)((x / WorldWidth + .5) * 640 - 5), (float)((z / WorldHeight + .5) * 512 - 5));
        mapCoordinates.Text = $"Положение: {x / 1000:F2} км восток, {z / 1000:F2} км юг от центра";
    }
    public override void _Input(InputEvent e)
    {
        if (e is InputEventKey key && key.Pressed && !key.Echo && key.Keycode == Key.Tab)
        {
            if (mapOpen) SetMap(false);
            SetInventory(!inventoryOpen);
            GetViewport().SetInputAsHandled();
        }
        else if (e is InputEventKey mapKey && mapKey.Pressed && !mapKey.Echo && mapKey.Keycode == Key.G)
        {
            if (inventoryOpen) SetInventory(false);
            SetMap(!mapOpen);
            GetViewport().SetInputAsHandled();
        }
    }
    public override void _UnhandledInput(InputEvent e)
    {
        if (mapOpen)
        {
            if (e is InputEventKey closeMap && closeMap.Pressed && closeMap.Keycode == Key.Escape) SetMap(false);
            return;
        }
        if (inventoryOpen)
        {
            if (e is InputEventKey closeKey && closeKey.Pressed && closeKey.Keycode == Key.Escape) SetInventory(false);
            return;
        }
        if (e is InputEventMouseMotion motion && Input.MouseMode == Input.MouseModeEnum.Captured)
        {
            player.RotateY(-motion.Relative.X * .0025f);
            pitch = Mathf.Clamp(pitch - motion.Relative.Y * .0025f, -1.45f, 1.45f);
            camera.Rotation = new Vector3(pitch, 0, 0);
        }
        if (e is InputEventMouseButton mouse && mouse.Pressed && mouse.ButtonIndex == MouseButton.Left)
        {
            if (Input.MouseMode != Input.MouseModeEnum.Captured) Input.MouseMode = Input.MouseModeEnum.Captured;
            else Hit();
        }
        if (e is not InputEventKey key || !key.Pressed || key.Echo) return;
        switch (key.Keycode)
        {
            case Key.Escape: Input.MouseMode = Input.MouseMode == Input.MouseModeEnum.Captured ? Input.MouseModeEnum.Visible : Input.MouseModeEnum.Captured; break;
            case Key.Key1: Craft("топор", 40, 25); break;
            case Key.Key2: Craft("кирка", 35, 35); break;
            case Key.Key3: Craft("копьё", 60, 0); break;
            case Key.Key4: CraftBench(); break;
            case Key.Key5: BuildBase(); break;
            case Key.Key6: UpgradeBase(); break;
            case Key.Key7: Store(); break;
            case Key.Key8: Eat(); break;
            case Key.Q: Equip("камень"); break;
            case Key.R: if (baseNode != null) { player.GlobalPosition = baseNode.GlobalPosition + new Vector3(0, 1.1f, 5); Say("Вы вернулись к базе."); } break;
        }
        RefreshHud();
    }
    public override void _PhysicsProcess(double delta)
    {
        var input = Vector2.Zero;
        if (Input.MouseMode == Input.MouseModeEnum.Captured)
        {
            if (Input.IsPhysicalKeyPressed(Key.W)) input.Y -= 1;
            if (Input.IsPhysicalKeyPressed(Key.S)) input.Y += 1;
            if (Input.IsPhysicalKeyPressed(Key.A)) input.X -= 1;
            if (Input.IsPhysicalKeyPressed(Key.D)) input.X += 1;
        }
        input = input.Normalized();
        Vector3 direction = player.Transform.Basis * new Vector3(input.X, 0, input.Y);
        Vector3 velocity = player.Velocity;
        velocity.X = direction.X * 5; velocity.Z = direction.Z * 5;
        velocity.Y -= 20 * (float)delta;
        if (Input.IsPhysicalKeyPressed(Key.Space) && player.IsOnFloor() && Input.MouseMode == Input.MouseModeEnum.Captured) velocity.Y = 7;
        player.Velocity = velocity; player.MoveAndSlide();
        if (player.GlobalPosition.Y < -10) player.GlobalPosition = new Vector3(0, 2, 0);
        double absoluteX = originX + player.Position.X, absoluteZ = originZ + player.Position.Z;
        if (Math.Abs(absoluteX) > WorldWidth / 2 || Math.Abs(absoluteZ) > WorldHeight / 2)
            player.Position = new Vector3((float)(Math.Clamp(absoluteX, -WorldWidth / 2, WorldWidth / 2) - originX), player.Position.Y, (float)(Math.Clamp(absoluteZ, -WorldHeight / 2, WorldHeight / 2) - originZ));
        RebaseWorld();
        UpdateChunks();
        UpdateCreatures((float)delta);
        hitCooldown = Math.Max(0, hitCooldown - delta);
        if (messageTimer > 0) { messageTimer -= delta; if (messageTimer <= 0) message.Text = ""; }
        hungerTimer += delta;
        if (hungerTimer >= 15) { hungerTimer -= 15; food = Math.Max(0, food - 5); if (food == 0) Damage(5); RefreshHud(); }
        if (baseNode != null)
        {
            upkeepTimer += delta;
            if (upkeepTimer >= 30)
            {
                upkeepTimer -= 30;
                if (stoneBase && stoneInCupboard >= 10) stoneInCupboard -= 10;
                else if (!stoneBase && woodInCupboard >= 10) woodInCupboard -= 10;
                else { baseHealth -= 20; Say("База гниёт: в шкафу нет нужного материала!"); }
                if (baseHealth <= 0) DestroyBase();
                RefreshHud();
            }
        }
    }
    private void Hit()
    {
        if (hitCooldown > 0) return;
        hitCooldown = .45;
        Vector3 start = camera.GlobalPosition;
        var query = PhysicsRayQueryParameters3D.Create(start, start - camera.GlobalBasis.Z * 4);
        query.Exclude = new Godot.Collections.Array<Rid> { player.GetRid() };
        var result = GetWorld3D().DirectSpaceState.IntersectRay(query);
        if (result.Count == 0) return;
        var collider = result["collider"].AsGodotObject() as Node;
        Node? target = collider?.GetParent();
        if (target is ResourceNode resource)
        {
            int amount = resource.Kind switch { "дерево" => equipped == "топор" ? 20 : 10, "камень" => equipped == "кирка" ? 20 : 10, _ => 15 };
            string item = resource.Kind switch { "дерево" => "wood", "камень" => "stone", _ => "cloth" };
            bag[item] += amount; resource.Hits--;
            Say($"Добыто: {resource.Kind} +{amount}");
            if (resource.Hits <= 0) resource.QueueFree();
        }
        else if (target is Creature creature)
        {
            creature.Hp -= equipped == "копьё" ? 35 : 15;
            Say($"Попадание! Здоровье зверя: {Math.Max(0, creature.Hp)}");
            if (creature.Hp <= 0) { creatures.Remove(creature); creature.QueueFree(); food = Math.Min(100, food + 25); Say("Зверь побеждён: сытость +25."); }
        }
        RefreshHud();
    }
    private bool Pay(int wood, int stone)
    {
        if (bag["wood"] < wood || bag["stone"] < stone) { Say($"Недостаточно ресурсов: нужно дерева {wood}, камня {stone}."); return false; }
        bag["wood"] -= wood; bag["stone"] -= stone; return true;
    }
    private void Craft(string name, int wood, int stone)
    {
        if (name == "топор" && axe || name == "кирка" && pickaxe || name == "копьё" && spear) { Equip(name); return; }
        if (!Pay(wood, stone)) return;
        if (name == "топор") axe = true; else if (name == "кирка") pickaxe = true; else spear = true;
        Equip(name);
        Say($"Создано и выбрано: {name}.");
    }
    private bool NearBase() => baseNode != null && player.GlobalPosition.DistanceTo(baseNode.GlobalPosition) < 8;
    private void CraftBench()
    {
        if (!NearBase()) { Say("Сначала постройте базу и подойдите к ней."); return; }
        if (bench >= 3) { Say("Верстак уже максимального уровня."); return; }
        int wood = 50 * (bench + 1), stone = 30 * (bench + 1);
        if (Pay(wood, stone)) { bench++; Say($"Верстак улучшен до уровня {bench}."); }
    }
    private void BuildBase()
    {
        if (baseNode != null) { Say("База уже построена."); return; }
        if (!Pay(120, 80)) return;
        Vector3 pos = player.GlobalPosition - player.GlobalBasis.Z * 5;
        pos.Y = 0;
        baseNode = new Node3D { Position = pos }; AddChild(baseNode);
        DrawBase();
        baseHealth = 100; upkeepTimer = 0;
        Say("База построена! Подойдите и нажмите 7, чтобы заполнить шкаф.");
    }
    private void DrawBase()
    {
        if (baseNode == null) return;
        foreach (Node child in baseNode.GetChildren()) child.QueueFree();
        Color color = stoneBase ? new Color("929590") : new Color("956c45");
        Box(baseNode, new Vector3(0, .1f, 0), new Vector3(5, .3f, 5), color, true);
        Box(baseNode, new Vector3(-2.4f, 1.6f, 0), new Vector3(.2f, 3, 5), color, true);
        Box(baseNode, new Vector3(2.4f, 1.6f, 0), new Vector3(.2f, 3, 5), color, true);
        Box(baseNode, new Vector3(0, 1.6f, -2.4f), new Vector3(5, 3, .2f), color, true);
        Box(baseNode, new Vector3(-1.65f, 1.6f, 2.4f), new Vector3(1.7f, 3, .2f), color, true);
        Box(baseNode, new Vector3(1.65f, 1.6f, 2.4f), new Vector3(1.7f, 3, .2f), color, true);
        Box(baseNode, new Vector3(0, 3.15f, 0), new Vector3(5, .25f, 5), color, true);
        Box(baseNode, new Vector3(-1.7f, .7f, -1.7f), new Vector3(.8f, 1.4f, .8f), new Color("5b4433"));
    }
    private void UpgradeBase()
    {
        if (!NearBase()) { Say("Подойдите к базе."); return; }
        if (stoneBase) { Say("База уже каменная."); return; }
        if (bench < 1) { Say("Для улучшения нужен верстак 1 уровня (клавиша 4)."); return; }
        if (!Pay(0, 150)) return;
        stoneBase = true; baseHealth = 100; DrawBase(); Say("База улучшена до каменной. Теперь в шкаф нужен камень.");
    }
    private void Store()
    {
        if (!NearBase()) { Say("Подойдите к базе."); return; }
        woodInCupboard += bag["wood"]; stoneInCupboard += bag["stone"];
        bag["wood"] = bag["stone"] = 0; Say("Дерево и камень помещены в шкаф.");
    }
    private void Eat()
    {
        if (bag["cloth"] < 10) { Say("Для еды нужно 10 ткани (временная механика прототипа)."); return; }
        bag["cloth"] -= 10; food = Math.Min(100, food + 25); Say("Сытость восстановлена на 25.");
    }
    private void DestroyBase()
    {
        baseNode?.QueueFree(); baseNode = null; bench = 0; stoneBase = false; woodInCupboard = stoneInCupboard = 0;
        Say("База разрушилась от гниения вместе с верстаком и ресурсами шкафа!", 6);
    }
    private void SpawnCreature(Vector3 position)
    {
        var creature = new Creature { Position = position }; AddChild(creature); creatures.Add(creature);
        Box(creature, new Vector3(0, .55f, 0), new Vector3(1.3f, .8f, 1.8f), new Color("67493b"));
        Box(creature, new Vector3(0, .65f, -.9f), new Vector3(.8f, .7f, .6f), new Color("795543"));
        AddCollider(creature, new BoxShape3D { Size = new Vector3(1.4f, 1.2f, 2.1f) }, new Vector3(0, .6f, 0));
    }
    private void UpdateCreatures(float delta)
    {
        foreach (var c in creatures)
        {
            c.AttackTimer = Math.Max(0, c.AttackTimer - delta);
            Vector3 diff = player.GlobalPosition - c.GlobalPosition; diff.Y = 0;
            float distance = diff.Length();
            if (distance < 12 && distance > 1.6f) c.GlobalPosition += diff.Normalized() * 2.2f * delta;
            if (distance < 1.8f && c.AttackTimer <= 0) { c.AttackTimer = 1.5; Damage(10); }
        }
    }
    private void Damage(int amount)
    {
        health -= amount;
        if (health <= 0)
        {
            health = 100; food = 70; bag["wood"] = bag["stone"] = bag["cloth"] = 0;
            player.GlobalPosition = baseNode != null ? baseNode.GlobalPosition + new Vector3(0, 2, 5) : new Vector3((float)-originX, 2, (float)-originZ);
            Say("Вы погибли и возродились. Ресурсы потеряны.", 5);
        }
        else Say($"Вы получили урон: -{amount} здоровья.");
        RefreshHud();
    }
    private void Say(string text, double seconds = 3) { message.Text = text; messageTimer = seconds; }
    private void RefreshHud()
    {
        if (inventoryOpen) RefreshInventory();
        hud.Text = $"ДИКИЙ ОСТРОВ — черновик\nЗдоровье: {health}   Сытость: {food}\nДерево: {bag["wood"]}   Камень: {bag["stone"]}   Ткань: {bag["cloth"]}\nВ руках: {equipped}\nВерстак: {bench}   База: {(baseNode == null ? "нет" : $"{baseHealth}% ({(stoneBase ? "камень" : "дерево")})")}\nШкаф: дерево {woodInCupboard}, камень {stoneInCupboard}\nКаждые 30 сек. база требует 10 ед. своего материала.";
    }
}

public partial class ResourceNode : Node3D
{
    public string Kind = ""; public int Hits;
    public ResourceNode() { }
    public ResourceNode(string kind, int hits, Vector3 position) { Kind = kind; Hits = hits; Position = position; }
}
public partial class Creature : Node3D
{
    public int Hp = 70;
    public double AttackTimer;
}
