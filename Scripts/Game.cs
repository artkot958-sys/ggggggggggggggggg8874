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
    private readonly int avatarId = Random.Shared.Next(15);
    private readonly List<Node3D> questNpcs = new();
    private int questProgress;
    private bool questActive, questFinished;
    private double swingTime;
    private StandardMaterial3D asphaltMaterial = null!;
    private static readonly Color[] SkinColors = { new("e3b691"), new("c58a63"), new("976745"), new("754d37"), new("d3a47d") };
    private static readonly Color[] ShirtColors = { new("6c7861"), new("77564b"), new("465a62") };
    private Node3D heldModel = null!;
    // World coordinates remain in doubles; visible geometry is kept near the origin.
    private const double WorldWidth = 4_000_000, WorldHeight = 3_200_000;
    private const int ChunkSize = 400, TileSize = 25;
    private double originX, originZ;
    private readonly Dictionary<(long, long), Node3D> chunks = new();
    private Node3D terrainRoot = null!;
    private FastNoiseLite terrainNoise = null!, reliefNoise = null!;
    private StandardMaterial3D barkMaterial = null!, stoneMaterial = null!, leafMaterial = null!, plankMaterial = null!, rustMaterial = null!;
    private ShaderMaterial terrainMaterial = null!;
    private Node3D landmark = null!;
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
    private readonly bool movementTest = OS.GetEnvironment("WILD_ISLAND_MOVEMENT_TEST") == "1";
    private int movementTestTicks;
    private float movementTestStartX;

    public override void _Ready()
    {
        MakeWorld();
        MakePlayer();
        UpdateChunks();
        MakeLandmark();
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
        terrainNoise = new FastNoiseLite { Seed = 173, Frequency = .0000035f };
        reliefNoise = new FastNoiseLite { Seed = 472, Frequency = .002f };
        barkMaterial = Textured("bark"); stoneMaterial = Textured("stone");
        leafMaterial = Textured("leaves"); plankMaterial = Textured("planks"); rustMaterial = Textured("rust"); asphaltMaterial = Textured("asphalt");
        terrainMaterial = new ShaderMaterial { Shader = GD.Load<Shader>("res://Assets/terrain.gdshader") };
        terrainMaterial.SetShaderParameter("grass_tex", GD.Load<Texture2D>("res://Assets/grass.png"));
        terrainMaterial.SetShaderParameter("sand_tex", GD.Load<Texture2D>("res://Assets/sand.png"));
        terrainMaterial.SetShaderParameter("snow_tex", GD.Load<Texture2D>("res://Assets/snow.png"));
        terrainRoot = new Node3D(); AddChild(terrainRoot);

    }
    // Smoothed irregular coast and branching waterways follow the marked reference approximately.
    private float LandValue(double x, double z)
    {
        double nx = x / (WorldWidth / 2), nz = z / (WorldHeight / 2);
        double center = .025 * Math.Sin(nz * 5);
        double halfWidth = .75 - .22 * Math.Pow(Math.Abs(nz), 2) + .075 * Math.Sin(nz * 8 + 1.4) + .035 * Math.Sin(nz * 17);
        double coast = Math.Min(halfWidth - Math.Abs(nx - center), .92 - Math.Abs(nz));
        coast += terrainNoise.GetNoise2D((float)x, (float)z) * .022;
        return (float)coast;
    }
    private bool IsWater(double x, double z)
    {
        if (LandValue(x, z) < 0) return true;
        double nx = x / (WorldWidth / 2), nz = z / (WorldHeight / 2);
        double river1 = -.03 + .12 * Math.Sin(nz * 5.4) - .08 * nz;
        double river2 = .30 + .06 * Math.Sin(nz * 7 + 1.5);
        bool main = nz > -.86 && nz < .94 && Math.Abs(nx - river1) < .012;
        bool branch = nz > -.33 && nz < .97 && Math.Abs(nx - river2) < .010;
        bool tributary = nz > -.85 && nz < -.34 && Math.Abs(nx - (-.30 - .55 * (nz + .85))) < .012;
        bool southBranch = nz > .15 && nz < .90 && Math.Abs(nx - (-.15 - .36 * (nz - .15))) < .010;
        bool lakeNorth = Math.Pow((nx - .32) / .11, 2) + Math.Pow((nz + .60) / .07, 2) < 1;
        bool lakeCenter = Math.Pow((nx - .19) / .035, 2) + Math.Pow((nz + .12) / .035, 2) < 1;
        bool lakeSouth = Math.Pow((nx - .29) / .04, 2) + Math.Pow((nz - .71) / .035, 2) < 1;
        return main || branch || tributary || southBranch || lakeNorth || lakeCenter || lakeSouth;
    }
    private Color WorldColor(double x, double z)
    {
        double north = z / (WorldHeight / 2);
        float land = LandValue(x, z);
        bool water = IsWater(x, z);
        if (water) return north < -.43 && land > 0 ? new Color("b8d8df") : new Color("306879");
        if (land < .025f) return new Color("c4b58b");
        float noise = terrainNoise.GetNoise2D((float)x + 70000, (float)z - 40000);
        if (north < -.42 + noise * .10) return new Color("d9e1df");
        if (north > .43 + noise * .08) return new Color("b1a982");
        return noise > .12f ? new Color("758a50") : new Color("607743");
    }
    private float GridHeight(double x, double z)
    {
        return reliefNoise.GetNoise2D((float)x, (float)z) * 22f + reliefNoise.GetNoise2D((float)x * 2.2f + 15000, (float)z * 2.2f) * 4f;
    }
    // Match the triangle mesh exactly so objects do not float on slopes.
    private float SurfaceHeight(double x, double z)
    {
        double gx = Math.Floor(x / TileSize) * TileSize, gz = Math.Floor(z / TileSize) * TileSize;
        float u = (float)((x - gx) / TileSize), v = (float)((z - gz) / TileSize);
        float a = GridHeight(gx, gz), b = GridHeight(gx, gz + TileSize), c = GridHeight(gx + TileSize, gz), d = GridHeight(gx + TileSize, gz + TileSize);
        return u + v <= 1 ? a + u * (c - a) + v * (b - a) : d + (1 - u) * (b - d) + (1 - v) * (c - d);
    }
    private static StandardMaterial3D Textured(string name) => new()
    {
        AlbedoTexture = GD.Load<Texture2D>($"res://Assets/{name}.png"),
        Roughness = 1,
        TextureFilter = BaseMaterial3D.TextureFilterEnum.LinearWithMipmaps
    };
    private void MakeLandmark()
    {
        // A small original derelict structure lets the player see the metal material at spawn.
        landmark = new Node3D { Position = new Vector3(35, SurfaceHeight(35, -35), -35) }; AddChild(landmark);
        var slab = Box(landmark, new Vector3(0, .1f, 0), new Vector3(7, .2f, 6), Colors.White, true); slab.MaterialOverride = stoneMaterial;
        var wall = Box(landmark, new Vector3(0, 1.7f, -2.8f), new Vector3(7, 3.2f, .25f), Colors.White, true); wall.MaterialOverride = rustMaterial;
        var left = Box(landmark, new Vector3(-3.35f, 1.7f, 0), new Vector3(.25f, 3.2f, 6), Colors.White, true); left.MaterialOverride = rustMaterial;
        var roof = Box(landmark, new Vector3(0, 3.4f, 0), new Vector3(7.2f, .2f, 6.2f), Colors.White, true); roof.MaterialOverride = rustMaterial;
    }
    private void MakeTree(Node3D root, Random rnd, bool conifer)
    {
        float scale = .85f + (float)rnd.NextDouble() * .6f;
        root.Scale = Vector3.One * scale;
        var trunk = new MeshInstance3D { Mesh = new CylinderMesh { TopRadius = .22f, BottomRadius = .42f, Height = 4.5f, RadialSegments = 8 }, Position = new Vector3(0, 2.25f, 0), MaterialOverride = barkMaterial };
        root.AddChild(trunk);
        if (conifer)
        {
            for (int i = 0; i < 4; i++)
            {
                var crown = new MeshInstance3D { Mesh = new CylinderMesh { TopRadius = 0, BottomRadius = 1.8f - i * .25f, Height = 2.5f, RadialSegments = 9 }, Position = new Vector3(0, 3.1f + i * .8f, 0), MaterialOverride = leafMaterial };
                root.AddChild(crown);
            }
        }
        else
        {
            for (int i = 0; i < 7; i++)
            {
                float angle = i * 2.4f, radius = i == 0 ? 0 : 1.2f;
                var leaves = Sphere(root, new Vector3(Mathf.Cos(angle) * radius, 4.2f + (i % 3) * .45f, Mathf.Sin(angle) * radius), 1.15f, i % 2 == 0 ? new Color("426b39") : new Color("567a42"));
                leaves.MaterialOverride = leafMaterial;
                leaves.Scale = new Vector3(1.1f, .85f, 1.1f);
            }
            for (int i = 0; i < 3; i++)
            {
                var branch = Box(root, new Vector3((i - 1) * .45f, 3.4f, 0), new Vector3(.17f, 1.2f, .17f), new Color("6c4b30"));
                branch.RotationDegrees = new Vector3(0, i * 40, (i - 1) * -38);
            }
        }
        AddCollider(root, new CylinderShape3D { Radius = .42f, Height = 4.5f }, new Vector3(0, 2.25f, 0));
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
        // One mesh and one collision shape per chunk, rather than thousands of terrain nodes.
        var surface = new SurfaceTool(); surface.Begin(Mesh.PrimitiveType.Triangles);
        void Vertex(int x, int z)
        {
            double wx = cx * ChunkSize + x, wz = cz * ChunkSize + z;
            surface.SetNormal(Vector3.Up); surface.SetColor(WorldColor(wx, wz)); surface.SetUV(new Vector2(x / 6f, z / 6f));
            surface.AddVertex(new Vector3(x, GridHeight(wx, wz), z));
        }
        for (int x = 0; x < ChunkSize; x += TileSize) for (int z = 0; z < ChunkSize; z += TileSize)
        {
            // Godot treats clockwise triangles as front-facing; the collision side must face up.
            Vertex(x, z); Vertex(x + TileSize, z); Vertex(x, z + TileSize);
            Vertex(x + TileSize, z); Vertex(x + TileSize, z + TileSize); Vertex(x, z + TileSize);
        }
        var mesh = surface.Commit();
        var land = new MeshInstance3D { Mesh = mesh, MaterialOverride = terrainMaterial };
        chunk.AddChild(land);
        AddCollider(chunk, mesh.CreateTrimeshShape(), Vector3.Zero);
        var rnd = new Random(unchecked((int)(cx * 73856093 ^ cz * 19349663 ^ 173)));
        AddAbandonedPlaces(chunk, cx, cz, rnd);
        for (int i = 0; i < 90; i++)
        {
            float x = (float)rnd.NextDouble() * ChunkSize, z = (float)rnd.NextDouble() * ChunkSize;
            double wx = cx * ChunkSize + x, wz = cz * ChunkSize + z;
            if (LandValue(wx, wz) < .03f || IsWater(wx, wz) || (wx * wx + wz * wz < 65)) continue;
            int type = rnd.Next(3);
            var resource = new ResourceNode(type == 0 ? "дерево" : type == 1 ? "камень" : "ткань", type == 2 ? 1 : 5, new Vector3(x, SurfaceHeight(wx, wz), z));
            chunk.AddChild(resource);
            if (type == 0)
            {
                MakeTree(resource, rnd, rnd.Next(2) == 0);
            }
            else if (type == 1)
            {
                var model = Sphere(resource, new Vector3(0, .55f, 0), .8f, new Color("8c908b")); model.Scale = new Vector3(1.2f, .7f, 1); model.MaterialOverride = stoneMaterial;
                AddCollider(resource, new SphereShape3D { Radius = .8f }, new Vector3(0, .55f, 0));
            }
            else
            {
                Box(resource, new Vector3(0, .35f, 0), new Vector3(.5f, .7f, .5f), new Color("7ca641"));
                AddCollider(resource, new BoxShape3D { Size = new Vector3(.8f, 1, .8f) }, new Vector3(0, .5f, 0));
            }
        }
        for (int i = 0; i < 80; i++)
        {
            float x = (float)rnd.NextDouble() * ChunkSize, z = (float)rnd.NextDouble() * ChunkSize;
            double wx = cx * ChunkSize + x, wz = cz * ChunkSize + z;
            if (IsWater(wx, wz) || LandValue(wx, wz) < .03f) continue;
            var plant = new Node3D { Position = new Vector3(x, SurfaceHeight(wx, wz), z) }; chunk.AddChild(plant);
            if (i % 5 == 0)
            {
                for (int k = 0; k < 3; k++) Sphere(plant, new Vector3((k - 1) * .45f, .55f, (k % 2) * .3f), .55f, new Color("567744"));
            }
            else
            {
                for (int k = 0; k < 3; k++)
                {
                    var blade = Box(plant, new Vector3((k - 1) * .12f, .25f, 0), new Vector3(.055f, .5f, .035f), i % 3 == 0 ? new Color("b2a54f") : new Color("81994c"));
                    blade.RotationDegrees = new Vector3(0, k * 45, (k - 1) * 18);
                }
            }
        }
    }
    private void AddAbandonedPlaces(Node3D chunk, long cx, long cz, Random rnd)
    {
        // All roads and landmarks are local to the streamed chunk and disappear with it.
        // A few handcrafted starting locations guarantee the player can find them on foot.
        bool initialShop = cx == 0 && cz == 0;
        bool initialStation = cx == -1 && cz == 0;
        bool initialAirport = cx == 0 && cz == -1;
        bool otherLocation = !initialShop && !initialStation && !initialAirport && rnd.Next(8) == 0;
        if (!initialShop && !initialStation && !initialAirport && !otherLocation) return;
        float x = initialStation ? 335 : initialAirport ? 140 : initialShop ? 65 : 160;
        float z = initialAirport ? 330 : initialShop || initialStation ? 65 : 170;
        double wx = cx * ChunkSize + x, wz = cz * ChunkSize + z;
        if (IsWater(wx, wz)) return;
        float y = SurfaceHeight(wx, wz);
        var site = new Node3D { Position = new Vector3(x, y, z) }; chunk.AddChild(site);
        if (initialAirport) MakeAirport(site);
        else if (initialStation || (otherLocation && rnd.Next(2) == 0)) MakeStation(site);
        else MakeShop(site);
        if (!initialAirport && (initialShop || initialStation || rnd.Next(2) == 0)) AddQuestNpc(site);
        // Short weathered asphalt sections, not yet a connected road network.
        for (int n = -2; n <= 2; n++)
        {
            float roadX = x + n * 18;
            double roadWorldX = cx * ChunkSize + roadX, roadWorldZ = cz * ChunkSize + z + 22;
            float roadY = SurfaceHeight(roadWorldX, roadWorldZ);
            var road = Box(chunk, new Vector3(roadX, roadY + .16f, z + 22), new Vector3(18, .12f, 7), Colors.White);
            road.MaterialOverride = asphaltMaterial;
        }
    }
    private MeshInstance3D SiteBox(Node3D root, Vector3 pos, Vector3 size, Material material, bool solid = true)
    {
        var part = Box(root, pos, size, Colors.White, solid); part.MaterialOverride = material; return part;
    }
    private void MakeShop(Node3D root)
    {
        SiteBox(root, new Vector3(0, .2f, 0), new Vector3(12, .4f, 9), stoneMaterial);
        SiteBox(root, new Vector3(0, 2, -4.3f), new Vector3(12, 4, .4f), stoneMaterial);
        SiteBox(root, new Vector3(-5.8f, 2, 0), new Vector3(.4f, 4, 9), stoneMaterial);
        SiteBox(root, new Vector3(5.8f, 2, 0), new Vector3(.4f, 4, 9), stoneMaterial);
        SiteBox(root, new Vector3(-3.7f, 2, 4.3f), new Vector3(4.3f, 4, .35f), plankMaterial);
        SiteBox(root, new Vector3(3.7f, 2, 4.3f), new Vector3(4.3f, 4, .35f), plankMaterial);
        SiteBox(root, new Vector3(0, 4.1f, 0), new Vector3(12, .3f, 9), rustMaterial);
        SiteLabel(root, "ЗАБРОШЕННЫЙ МАГАЗИН", new Vector3(0, 4.4f, 4.6f));
    }
    private void MakeStation(Node3D root)
    {
        MakeShop(root);
        SiteLabel(root, "СТАРАЯ ЗАПРАВКА", new Vector3(0, 7, 1));
        for (int i = -1; i <= 1; i += 2)
        {
            SiteBox(root, new Vector3(i * 4, 1.1f, 9), new Vector3(1.2f, 2.2f, 1.1f), rustMaterial);
            SiteBox(root, new Vector3(i * 5, 2.2f, 12), new Vector3(.35f, 4.4f, .35f), rustMaterial);
        }
        SiteBox(root, new Vector3(0, 4.4f, 12), new Vector3(13, .3f, 7), rustMaterial);
    }
    private void MakeAirport(Node3D root)
    {
        SiteBox(root, new Vector3(0, .2f, 0), new Vector3(45, .4f, 20), stoneMaterial);
        SiteBox(root, new Vector3(0, 5, -9.7f), new Vector3(45, 10, .6f), rustMaterial);
        SiteBox(root, new Vector3(-22, 5, 0), new Vector3(.6f, 10, 20), rustMaterial);
        SiteBox(root, new Vector3(22, 5, 0), new Vector3(.6f, 10, 20), rustMaterial);
        SiteBox(root, new Vector3(0, 10, 0), new Vector3(45, .4f, 20), rustMaterial);
        for (int i = -2; i <= 2; i++) SiteBox(root, new Vector3(i * 20, .18f, 30), new Vector3(20, .3f, 18), asphaltMaterial, false);
        SiteLabel(root, "ЗАБРОШЕННЫЙ АЭРОПОРТ", new Vector3(0, 10.8f, 10));
    }
    private void SiteLabel(Node3D root, string text, Vector3 pos)
    {
        root.AddChild(new Label3D { Text = text, Position = pos, FontSize = 38, PixelSize = .012f, Billboard = BaseMaterial3D.BillboardModeEnum.Enabled, NoDepthTest = false });
    }
    private void AddQuestNpc(Node3D site)
    {
        var npc = new Node3D { Position = new Vector3(8, 0, 8) }; site.AddChild(npc); questNpcs.Add(npc);
        Box(npc, new Vector3(0, .8f, 0), new Vector3(.7f, 1, .35f), new Color("a66b3e"));
        Sphere(npc, new Vector3(0, 1.55f, 0), .27f, new Color("c6926a"));
        Box(npc, new Vector3(-.21f, .2f, 0), new Vector3(.25f, .55f, .3f), new Color("484d48"));
        Box(npc, new Vector3(.21f, .2f, 0), new Vector3(.25f, .55f, .3f), new Color("484d48"));
        SiteLabel(npc, "!  ВЫЖИВШИЙ • E", new Vector3(0, 2.3f, 0));
    }
    private void InteractNpc()
    {
        questNpcs.RemoveAll(n => !GodotObject.IsInstanceValid(n) || n.IsQueuedForDeletion() || !n.IsInsideTree());
        bool near = false;
        foreach (var npc in questNpcs) if (npc.GlobalPosition.DistanceTo(player.GlobalPosition) < 5) { near = true; break; }
        if (!near) { Say("Рядом нет персонажа. Найдите выжившего у магазина или заправки."); return; }
        if (questFinished) { Say("Выживший: спасибо за помощь!"); return; }
        if (!questActive) { questActive = true; questProgress = 0; Say("Задание: добудьте 100 дерева и вернитесь к выжившему.", 6); }
        else if (questProgress >= 100) { questActive = false; questFinished = true; bag["stone"] += 75; Say("Задание выполнено! Награда: 75 камня.", 6); }
        else Say($"Выживший: добыто дерева {questProgress}/100. Возвращайтесь, когда соберёте.", 5);
    }
    private void RebaseWorld()
    {
        if (Math.Abs(player.Position.X) < 1000 && Math.Abs(player.Position.Z) < 1000) return;
        var shift = new Vector3(Mathf.Round(player.Position.X / ChunkSize) * ChunkSize, 0, Mathf.Round(player.Position.Z / ChunkSize) * ChunkSize);
        originX += shift.X; originZ += shift.Z;
        player.Position -= shift;
        foreach (var chunk in chunks.Values) chunk.Position -= shift;
        if (baseNode != null) baseNode.Position -= shift;
        if (landmark != null) landmark.Position -= shift;
        foreach (var creature in creatures) creature.Position -= shift;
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
        player = new CharacterBody3D { Position = new Vector3(0, SurfaceHeight(0, 0) + 2f, 0) };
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
        var controls = new Label { Text = "WASD — движение  |  пробел — прыжок  |  ЛКМ — добыча / атака  |  Tab — инвентарь  |  G — карта  |  E — NPC  |  Esc — курсор\n1 — топор   2 — кирка   3 — копьё   4 — верстак   5 — база   6 — улучшить базу\n7 — шкаф   8 — поесть (ткань)   Q — камень   R — вернуться к базе" };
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
        inventoryPanel.OffsetLeft = -475; inventoryPanel.OffsetTop = -235;
        inventoryPanel.OffsetRight = 475; inventoryPanel.OffsetBottom = 235;
        var background = new StyleBoxFlat { BgColor = new Color(.08f, .1f, .09f, .96f), BorderColor = new Color(.43f, .47f, .34f), BorderWidthLeft = 2, BorderWidthRight = 2, BorderWidthTop = 2, BorderWidthBottom = 2, ContentMarginLeft = 20, ContentMarginRight = 20, ContentMarginTop = 15, ContentMarginBottom = 15 };
        inventoryPanel.AddThemeStyleboxOverride("panel", background);
        canvas.AddChild(inventoryPanel);
        var column = new VBoxContainer(); inventoryPanel.AddChild(column);
        var title = new Label { Text = "ИНВЕНТАРЬ", HorizontalAlignment = HorizontalAlignment.Center };
        title.AddThemeFontSizeOverride("font_size", 28); column.AddChild(title);
        column.AddChild(new Label { Text = "Щёлкните по инструменту, чтобы взять его в руки. Tab или Esc — закрыть." });
        var content = new HBoxContainer { SizeFlagsVertical = Control.SizeFlags.ExpandFill }; column.AddChild(content);
        inventoryGrid = new GridContainer { Columns = 4, SizeFlagsVertical = Control.SizeFlags.ExpandFill };
        inventoryGrid.AddThemeConstantOverride("h_separation", 10);
        inventoryGrid.AddThemeConstantOverride("v_separation", 10);
        content.AddChild(inventoryGrid);
        MakeAvatarPreview(content);
        column.AddChild(new Label { Text = "Инвентарь не останавливает игру. При гибели ресурсы теряются." });
        foreach (var item in new[] { "камень-инструмент", "топор", "кирка", "копьё", "дерево", "камень", "ткань" }) icons[item] = CreateIcon(item);
    }
    private void MakeAvatarPreview(Container parent)
    {
        var layout = new VBoxContainer { CustomMinimumSize = new Vector2(210, 300) }; parent.AddChild(layout);
        var label = new Label { Text = $"ВАШ АВАТАР  {avatarId + 1}/15", HorizontalAlignment = HorizontalAlignment.Center };
        label.AddThemeFontSizeOverride("font_size", 18); layout.AddChild(label);
        var preview = new Control { CustomMinimumSize = new Vector2(200, 260) }; layout.AddChild(preview);
        void Part(float x, float y, float w, float h, Color color)
        {
            preview.AddChild(new ColorRect { Position = new Vector2(x, y), Size = new Vector2(w, h), Color = color, MouseFilter = Control.MouseFilterEnum.Ignore });
        }
        Color skin = SkinColors[avatarId % 5], shirt = ShirtColors[avatarId / 5], pants = new("353b38"), hair = new("3d2d24");
        Part(75, 15, 50, 12, hair); Part(75, 27, 50, 50, skin);
        Part(86, 46, 5, 5, Colors.Black); Part(109, 46, 5, 5, Colors.Black);
        Part(64, 82, 72, 80, shirt); Part(40, 87, 24, 72, shirt); Part(136, 87, 24, 72, shirt);
        Part(40, 155, 24, 20, skin); Part(136, 155, 24, 20, skin);
        Part(66, 162, 31, 82, pants); Part(103, 162, 31, 82, pants);
        Part(63, 240, 35, 12, new Color("222725")); Part(103, 240, 35, 12, new Color("222725"));
        layout.AddChild(new Label { Text = "Случайный облик\nна эту игровую сессию", HorizontalAlignment = HorizontalAlignment.Center });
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
        swingTime = 0;
        foreach (Node child in heldModel.GetChildren()) { heldModel.RemoveChild(child); child.QueueFree(); }
        // Forearm and hand follow the tool during the swing.
        var sleeve = Box(heldModel, new Vector3(.15f, -.35f, .06f), new Vector3(.16f, .38f, .15f), ShirtColors[avatarId / 5]);
        sleeve.RotationDegrees = new Vector3(0, 0, 25);
        var hand = Sphere(heldModel, new Vector3(.08f, -.18f, .01f), .095f, SkinColors[avatarId % 5]);
        hand.Scale = new Vector3(.8f, 1.15f, .8f);
        // Low-poly models with layered materials suggest wood grain, stone and cloth bindings.
        if (item == "камень")
        {
            var rock = Sphere(heldModel, Vector3.Zero, .18f, new Color("8d8b7d"));
            rock.Scale = new Vector3(1.25f, .75f, .9f); rock.MaterialOverride = stoneMaterial;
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
            case Key.E: InteractNpc(); break;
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
        if (movementTest)
        {
            movementTestTicks++;
            if (movementTestTicks == 45)
            {
                if (!player.IsOnFloor()) { GD.PrintErr("MOVEMENT_TEST_FAILED: player is not on ground"); GetTree().Quit(1); }
                movementTestStartX = player.Position.X;
            }
            if (movementTestTicks > 45 && movementTestTicks <= 100) input.X = 1;
        }
        input = input.Normalized();
        Vector3 direction = player.Transform.Basis * new Vector3(input.X, 0, input.Y);
        Vector3 velocity = player.Velocity;
        velocity.X = direction.X * 5; velocity.Z = direction.Z * 5;
        velocity.Y -= 20 * (float)delta;
        if (Input.IsPhysicalKeyPressed(Key.Space) && player.IsOnFloor() && Input.MouseMode == Input.MouseModeEnum.Captured) velocity.Y = 7;
        player.Velocity = velocity; player.MoveAndSlide();
        if (movementTest && movementTestTicks == 105)
        {
            if (player.Position.X - movementTestStartX < 2 || !player.IsOnFloor())
            {
                GD.PrintErr($"MOVEMENT_TEST_FAILED: displacement={player.Position.X - movementTestStartX}, grounded={player.IsOnFloor()}");
                GetTree().Quit(1);
            }
            else { GD.Print("MOVEMENT_TEST_PASSED"); GetTree().Quit(0); }
        }
        if (player.GlobalPosition.Y < SurfaceHeight(originX + player.Position.X, originZ + player.Position.Z) - 8) player.GlobalPosition = new Vector3(player.Position.X, SurfaceHeight(originX + player.Position.X, originZ + player.Position.Z) + 3, player.Position.Z);
        double absoluteX = originX + player.Position.X, absoluteZ = originZ + player.Position.Z;
        if (Math.Abs(absoluteX) > WorldWidth / 2 || Math.Abs(absoluteZ) > WorldHeight / 2)
            player.Position = new Vector3((float)(Math.Clamp(absoluteX, -WorldWidth / 2, WorldWidth / 2) - originX), player.Position.Y, (float)(Math.Clamp(absoluteZ, -WorldHeight / 2, WorldHeight / 2) - originZ));
        RebaseWorld();
        UpdateChunks();
        UpdateCreatures((float)delta);
        hitCooldown = Math.Max(0, hitCooldown - delta);
        if (swingTime > 0) swingTime = Math.Max(0, swingTime - delta);
        float swing = (float)Math.Sin((.45 - swingTime) / .45 * Math.PI);
        if (swingTime <= 0) swing = 0;
        heldModel.RotationDegrees = new Vector3(-swing * 55, swing * 18, -20 - swing * 30);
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
        hitCooldown = .45; swingTime = .45;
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
            if (questActive && item == "wood") questProgress = Math.Min(100, questProgress + amount);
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
        pos.Y = SurfaceHeight(originX + pos.X, originZ + pos.Z);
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
        foreach (Node node in baseNode.GetChildren()) if (node is MeshInstance3D part) part.MaterialOverride = stoneBase ? stoneMaterial : plankMaterial;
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
        position.Y = SurfaceHeight(originX + position.X, originZ + position.Z);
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
            if (distance < 12 && distance > 1.6f) { c.GlobalPosition += diff.Normalized() * 2.2f * delta; c.Position = new Vector3(c.Position.X, SurfaceHeight(originX + c.Position.X, originZ + c.Position.Z), c.Position.Z); }
            if (distance < 1.8f && c.AttackTimer <= 0) { c.AttackTimer = 1.5; Damage(10); }
        }
    }
    private void Damage(int amount)
    {
        health -= amount;
        if (health <= 0)
        {
            health = 100; food = 70; bag["wood"] = bag["stone"] = bag["cloth"] = 0;
            player.GlobalPosition = baseNode != null ? baseNode.GlobalPosition + new Vector3(0, 2, 5) : new Vector3((float)-originX, SurfaceHeight(0, 0) + 3, (float)-originZ);
            Say("Вы погибли и возродились. Ресурсы потеряны.", 5);
        }
        else Say($"Вы получили урон: -{amount} здоровья.");
        RefreshHud();
    }
    private void Say(string text, double seconds = 3) { message.Text = text; messageTimer = seconds; }
    private void RefreshHud()
    {
        if (inventoryOpen) RefreshInventory();
        string quest = questActive ? $"\nЗадание: дерево {questProgress}/100" : "";
        hud.Text = $"ДИКИЙ ОСТРОВ — черновик\nЗдоровье: {health}   Сытость: {food}\nДерево: {bag["wood"]}   Камень: {bag["stone"]}   Ткань: {bag["cloth"]}\nВ руках: {equipped}\nВерстак: {bench}   База: {(baseNode == null ? "нет" : $"{baseHealth}% ({(stoneBase ? "камень" : "дерево")})")}\nШкаф: дерево {woodInCupboard}, камень {stoneInCupboard}\nКаждые 30 сек. база требует 10 ед. своего материала.{quest}";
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
